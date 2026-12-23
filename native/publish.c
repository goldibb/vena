#include <sys/file.h>
#include <sys/stat.h>
#include <sys/types.h>

#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#define PUBLISH_TIMEOUT_SECONDS 2
#define PUBLISH_RETRY_NANOSECONDS 10000000L
#define PUBLISH_COPY_BUFFER 32768

typedef struct {
    char *db;
    char *lock;
    char *next;
    char *db_sidecar[3];
    char *next_sidecar[3];
} PublishPaths;

static char *copy_path(const uint8_t *path, size_t len) {
    char *copy;

    if (path == NULL || len == 0 || len == SIZE_MAX ||
        memchr(path, '\0', len) != NULL) return NULL;
    copy = malloc(len + 1);
    if (copy == NULL) return NULL;
    memcpy(copy, path, len);
    copy[len] = '\0';
    return copy;
}

static char *append_suffix(const char *base, const char *suffix) {
    size_t base_len = strlen(base);
    size_t suffix_len = strlen(suffix);
    char *result;

    if (base_len == SIZE_MAX || suffix_len > SIZE_MAX - base_len - 1) return NULL;
    result = malloc(base_len + suffix_len + 1);
    if (result == NULL) return NULL;
    memcpy(result, base, base_len);
    memcpy(result + base_len, suffix, suffix_len + 1);
    return result;
}

static void free_paths(PublishPaths *paths) {
    size_t i;

    free(paths->db);
    free(paths->lock);
    free(paths->next);
    for (i = 0; i < 3; ++i) {
        free(paths->db_sidecar[i]);
        free(paths->next_sidecar[i]);
    }
    memset(paths, 0, sizeof(*paths));
}

static int make_paths(PublishPaths *paths, const uint8_t *path, size_t len) {
    const char *suffixes[3] = {"-journal", "-wal", "-shm"};
    size_t i;

    memset(paths, 0, sizeof(*paths));
    paths->db = copy_path(path, len);
    if (paths->db == NULL) goto fail;
    paths->lock = append_suffix(paths->db, ".lock");
    paths->next = append_suffix(paths->db, ".next");
    if (paths->lock == NULL || paths->next == NULL) goto fail;
    for (i = 0; i < 3; ++i) {
        paths->db_sidecar[i] = append_suffix(paths->db, suffixes[i]);
        paths->next_sidecar[i] = append_suffix(paths->next, suffixes[i]);
        if (paths->db_sidecar[i] == NULL || paths->next_sidecar[i] == NULL) goto fail;
    }
    return 0;

fail:
    free_paths(paths);
    return -1;
}

static int inspect_regular(const char *path, struct stat *info, int *exists) {
    for (;;) {
        if (lstat(path, info) == 0) break;
        if (errno == EINTR) continue;
        if (errno == ENOENT) {
            *exists = 0;
            return 0;
        }
        return -1;
    }
    if (!S_ISREG(info->st_mode)) return -1;
    *exists = 1;
    return 0;
}

static int remove_regular(const char *path) {
    struct stat info;
    int exists;

    if (inspect_regular(path, &info, &exists) < 0) return -1;
    if (!exists) return 0;
    for (;;) {
        if (unlink(path) == 0) return 0;
        if (errno == EINTR) continue;
        if (errno == ENOENT) return 0;
        return -1;
    }
}

static int clean_staging(const PublishPaths *paths) {
    int result = 0;
    size_t i;

    for (i = 0; i < 3; ++i) {
        if (remove_regular(paths->next_sidecar[i]) < 0) result = -1;
    }
    if (remove_regular(paths->next) < 0) result = -1;
    return result;
}

static int validate_db(const PublishPaths *paths, int *exists, struct stat *info) {
    size_t i;

    if (inspect_regular(paths->db, info, exists) < 0) return -1;
    for (i = 0; i < 3; ++i) {
        struct stat sidecar_info;
        int sidecar_exists;

        if (inspect_regular(paths->db_sidecar[i], &sidecar_info, &sidecar_exists) < 0)
            return -1;
        /* SHM is WAL state as well as journal/WAL state. */
        if (sidecar_exists) return -1;
    }
    return 0;
}

static int open_file(const char *path, int flags, mode_t mode) {
    int fd;

    do {
        fd = open(path, flags, mode);
    } while (fd < 0 && errno == EINTR);
    return fd;
}

static int fd_info(int fd, struct stat *info) {
    int result;

    do {
        result = fstat(fd, info);
    } while (result < 0 && errno == EINTR);
    return result;
}

static int chmod_file(int fd, mode_t mode) {
    int result;

    do {
        result = fchmod(fd, mode);
    } while (result < 0 && errno == EINTR);
    return result;
}

static int sync_file(int fd) {
    int result;

    do {
        result = fsync(fd);
    } while (result < 0 && errno == EINTR);
    return result;
}

static int copy_bytes(int input, int output) {
    uint8_t buffer[PUBLISH_COPY_BUFFER];

    for (;;) {
        ssize_t count = read(input, buffer, sizeof(buffer));
        size_t offset = 0;

        if (count < 0) {
            if (errno == EINTR) continue;
            return -1;
        }
        if (count == 0) return 0;
        while (offset < (size_t)count) {
            ssize_t written = write(output, buffer + offset, (size_t)count - offset);

            if (written < 0) {
                if (errno == EINTR) continue;
                return -1;
            }
            if (written == 0) {
                errno = EIO;
                return -1;
            }
            offset += (size_t)written;
        }
    }
}

static int open_lock(const char *path) {
    struct stat before;
    struct stat after;
    int exists;
    int fd;

    if (inspect_regular(path, &before, &exists) < 0) return -1;
    fd = open_file(path, O_RDWR | O_CREAT | O_NOFOLLOW, 0600);
    if (fd < 0) return -1;
    if (fd_info(fd, &after) < 0 || !S_ISREG(after.st_mode) ||
        (exists && (before.st_dev != after.st_dev || before.st_ino != after.st_ino))) {
        (void)close(fd);
        return -1;
    }
    return fd;
}

static int time_reached(const struct timespec *now, const struct timespec *deadline) {
    return now->tv_sec > deadline->tv_sec ||
           (now->tv_sec == deadline->tv_sec && now->tv_nsec >= deadline->tv_nsec);
}

static int acquire_lock(int fd) {
    struct timespec deadline;
    struct timespec pause = {0, PUBLISH_RETRY_NANOSECONDS};

    if (clock_gettime(CLOCK_MONOTONIC, &deadline) < 0) return -1;
    deadline.tv_sec += PUBLISH_TIMEOUT_SECONDS;
    for (;;) {
        if (flock(fd, LOCK_EX | LOCK_NB) == 0) return 0;
        if (errno != EINTR && errno != EAGAIN && errno != EWOULDBLOCK) return -1;
        {
            struct timespec now;

            if (clock_gettime(CLOCK_MONOTONIC, &now) < 0) return -1;
            if (time_reached(&now, &deadline)) return -2;
        }
        if (nanosleep(&pause, NULL) < 0 && errno != EINTR) return -1;
    }
}

static int create_staging(const PublishPaths *paths, int source_exists,
                          const struct stat *source_info) {
    struct stat actual;
    int input = -1;
    int output = -1;
    int created = 0;
    int result = -1;

    if (source_exists) {
        input = open_file(paths->db, O_RDONLY | O_NOFOLLOW, 0);
        if (input < 0) goto done;
        if (fd_info(input, &actual) < 0 || !S_ISREG(actual.st_mode) ||
            actual.st_dev != source_info->st_dev || actual.st_ino != source_info->st_ino)
            goto done;
    }
    output = open_file(paths->next, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
    if (output < 0) goto done;
    created = 1;
    if (chmod_file(output, 0600) < 0) goto done;
    if (source_exists && copy_bytes(input, output) < 0) goto done;
    if (close(output) < 0) {
        output = -1;
        goto done;
    }
    output = -1;
    result = 0;

done:
    if (input >= 0) (void)close(input);
    if (output >= 0) (void)close(output);
    if (result != 0 && created) (void)remove_regular(paths->next);
    return result;
}

static int inspect_staging(const PublishPaths *paths, struct stat *info) {
    int exists;
    size_t i;

    if (inspect_regular(paths->next, info, &exists) < 0 || !exists) return -1;
    for (i = 0; i < 3; ++i) {
        struct stat sidecar_info;
        int sidecar_exists;

        if (inspect_regular(paths->next_sidecar[i], &sidecar_info, &sidecar_exists) < 0)
            return -1;
        if (sidecar_exists) return -1;
    }
    return 0;
}

static int sync_staging(const PublishPaths *paths, struct stat *staged_info) {
    struct stat actual;
    int fd;
    int result;

    if (inspect_staging(paths, staged_info) < 0) return -1;
    fd = open_file(paths->next, O_WRONLY | O_NOFOLLOW, 0);
    if (fd < 0) return -1;
    if (fd_info(fd, &actual) < 0 || !S_ISREG(actual.st_mode) ||
        actual.st_dev != staged_info->st_dev || actual.st_ino != staged_info->st_ino) {
        (void)close(fd);
        return -1;
    }
    result = sync_file(fd);
    if (close(fd) < 0) result = -1;
    return result;
}

static int publish_staging(const PublishPaths *paths) {
    struct stat staged_info;
    struct stat current_info;
    struct stat db_info;
    int db_exists;

    if (sync_staging(paths, &staged_info) < 0) return -1;
    if (validate_db(paths, &db_exists, &db_info) < 0) return -1;
    if (inspect_staging(paths, &current_info) < 0 ||
        current_info.st_dev != staged_info.st_dev || current_info.st_ino != staged_info.st_ino)
        return -1;
    if (rename(paths->next, paths->db) < 0) return -1;
    return 0;
}

static int clear_marker(int fd) {
    int result;
    do { result = ftruncate(fd, 0); } while (result < 0 && errno == EINTR);
    return result;
}

/* A held lock with this marker identifies an interrupted Vena write.
 * Never remove an unrelated sibling merely because it ends in .next. */
static int reserve_staging(const PublishPaths *paths, int fd) {
    static const char marker[] = "vena-stage-v1";
    char buf[sizeof marker];
    struct stat st;
    int exists;
    if (fd_info(fd, &st) < 0 || st.st_nlink != 1) return -1;
    ssize_t n;
    if (st.st_size != 0) {
        do { n = pread(fd, buf, sizeof buf, 0); } while (n < 0 && errno == EINTR);
        if (st.st_size != sizeof marker || n != sizeof buf ||
            memcmp(buf, marker, sizeof marker)) return -1;
        return clean_staging(paths);
    }
    for (size_t i = 0; i < 3; ++i) {
        if (inspect_regular(paths->next_sidecar[i], &st, &exists) < 0 || exists)
            return -1;
    }
    if (inspect_regular(paths->next, &st, &exists) < 0 || exists) return -1;
    do { n = pwrite(fd, marker, sizeof marker, 0); } while (n < 0 && errno == EINTR);
    if (n == sizeof marker) return 0;
    (void)clear_marker(fd);
    return -1;
}

int32_t vena_begin(const uint8_t *path, size_t len) {
    PublishPaths paths;
    struct stat source_info;
    int source_exists = 0;
    int lock_fd = -1;
    int lock_result;
    int32_t result = -1;

    if (make_paths(&paths, path, len) < 0) return -1;
    lock_fd = open_lock(paths.lock);
    if (lock_fd < 0) goto done;
    lock_result = acquire_lock(lock_fd);
    if (lock_result != 0) {
        result = lock_result;
        goto done;
    }
    if (validate_db(&paths, &source_exists, &source_info) < 0) goto done;
    if (reserve_staging(&paths, lock_fd) < 0) goto done;
    if (create_staging(&paths, source_exists, &source_info) < 0) {
        (void)clear_marker(lock_fd);
        goto done;
    }
    result = lock_fd;
    lock_fd = -1;

done:
    if (lock_fd >= 0) (void)close(lock_fd);
    free_paths(&paths);
    return result;
}

int32_t vena_finish(const uint8_t *path, size_t len, int32_t fd, int32_t publish) {
    PublishPaths paths;
    int result = 0;

    if (make_paths(&paths, path, len) < 0) {
        if (fd >= 0) (void)close((int)fd);
        return -1;
    }
    if (fd < 0) {
        result = -1;
    } else {
        if (publish == 1 && publish_staging(&paths) < 0) result = -1;
        /* Rollback and failed publication both discard the staging files. */
        if (clean_staging(&paths) < 0 || clear_marker(fd) < 0) result = -1;
        if (close((int)fd) < 0) result = -1;
    }
    free_paths(&paths);
    return result;
}
