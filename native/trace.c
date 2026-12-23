#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>

#define VENA_RECORD_MAX 4096u
#define VENA_PROCESS_CAP (4u * 1024u * 1024u)
#define VENA_NAME_MAX 128u
#define VENA_CREATE_ATTEMPTS 128u

typedef struct {
    int initialized;
    int stopped;
    dev_t directory_device;
    ino_t directory_inode;
    dev_t log_device;
    ino_t log_inode;
    char log_name[VENA_NAME_MAX];
    size_t written;
    unsigned long long sequence;
} VenaState;

static VenaState vena_state;

static int vena_valid_log(const struct stat *st)
{
    return S_ISREG(st->st_mode) && st->st_nlink == 1 && st->st_uid == getuid() &&
           (st->st_mode & 07777) == 0600;
}

// Compare opened directories, including case and Unicode aliases on APFS.
// Refuse tracing if any ancestor cannot be verified.
static int outside_checkout(int fd, struct stat current)
{
    struct stat cwd, parent;
    if (stat(".", &cwd) != 0) return 0;
    int cursor = dup(fd);
    if (cursor < 0) return 0;
    int outside = 0;
    for (unsigned depth = 0; depth < 512; ++depth) {
        if (current.st_dev == cwd.st_dev && current.st_ino == cwd.st_ino) break;
        int up = openat(cursor, "..", O_RDONLY | O_DIRECTORY | O_NOFOLLOW);
        if (up < 0) break;
        close(cursor);
        cursor = up;
        if (fstat(cursor, &parent) != 0) break;
        if (current.st_dev == parent.st_dev && current.st_ino == parent.st_ino) {
            outside = 1;
            break;
        }
        current = parent;
    }
    close(cursor);
    return outside;
}

static int vena_open_directory(const uint8_t *dir, size_t dir_len, int *fd_out,
                               struct stat *st_out)
{
    char *path;
    struct stat path_st;
    struct stat st;
    int flags = O_RDONLY | O_NOFOLLOW | O_NONBLOCK;
    int fd;

    if (dir == NULL || dir_len == 0 || dir_len == SIZE_MAX || dir[0] != '/') {
        return -1;
    }
    if (memchr(dir, '\0', dir_len) != NULL) {
        return -1;
    }
    while (dir_len > 1 && dir[dir_len - 1] == '/') {
        --dir_len;
    }
    path = malloc(dir_len + 1);
    if (path == NULL) {
        return -1;
    }
    memcpy(path, dir, dir_len);
    path[dir_len] = '\0';

    // A trailing /. would otherwise hide the last symlink from O_NOFOLLOW.
    for (char *part = path; *part; ) {
        part += strspn(part, "/");
        size_t n = strcspn(part, "/");
        if ((n == 1 && part[0] == '.') || (n == 2 && !memcmp(part, "..", 2))) {
            free(path);
            return -1;
        }
        part += n;
    }
    if (lstat(path, &path_st) != 0 || !S_ISDIR(path_st.st_mode)) {
        free(path);
        return -1;
    }
#ifdef O_DIRECTORY
    flags |= O_DIRECTORY;
#endif
    fd = open(path, flags);
    free(path);
    if (fd < 0) {
        return -1;
    }
    if (fstat(fd, &st) != 0 || !S_ISDIR(st.st_mode) ||
        st.st_uid != getuid() || (st.st_mode & 07777) != 0700 || !outside_checkout(fd, st)) {
        close(fd);
        return -1;
    }
    if (vena_state.initialized &&
        (st.st_dev != vena_state.directory_device ||
         st.st_ino != vena_state.directory_inode)) {
        close(fd);
        return -1;
    }
    *fd_out = fd;
    *st_out = st;
    return 0;
}

static int vena_open_log(int directory_fd, const struct stat *directory_st,
                         int *fd_out)
{
    if (!vena_state.initialized) {
        unsigned int attempt;

        for (attempt = 0; attempt < VENA_CREATE_ATTEMPTS; ++attempt) {
            char name[VENA_NAME_MAX];
            struct stat st;
            int name_length;
            int fd;

            name_length = snprintf(name, sizeof(name), "vena-%ld-%llu.jsonl",
                                   (long)getpid(), vena_state.sequence++);
            if (name_length < 0 || (size_t)name_length >= sizeof(name)) {
                return -1;
            }
            fd = openat(directory_fd, name,
                        O_WRONLY | O_CREAT | O_EXCL | O_APPEND | O_NOFOLLOW,
                        0600);
            if (fd < 0) {
                if (errno == EEXIST) {
                    continue;
                }
                return -1;
            }
            if (fchmod(fd, 0600) != 0 || fstat(fd, &st) != 0 ||
                !vena_valid_log(&st)) {
                close(fd);
                return -1;
            }
            vena_state.initialized = 1;
            vena_state.directory_device = directory_st->st_dev;
            vena_state.directory_inode = directory_st->st_ino;
            vena_state.log_device = st.st_dev;
            vena_state.log_inode = st.st_ino;
            memcpy(vena_state.log_name, name, (size_t)name_length + 1);
            vena_state.written = 0;
            *fd_out = fd;
            return 0;
        }
        return -1;
    }

    {
        struct stat st;
        int fd = openat(directory_fd, vena_state.log_name,
                        O_WRONLY | O_APPEND | O_NOFOLLOW | O_NONBLOCK);
        if (fd < 0) {
            return -1;
        }
        if (fstat(fd, &st) != 0 || !vena_valid_log(&st) ||
            st.st_dev != vena_state.log_device ||
            st.st_ino != vena_state.log_inode ||
            st.st_size != (off_t)vena_state.written) {
            close(fd);
            return -1;
        }
        *fd_out = fd;
        return 0;
    }
}

int32_t vena_trace(const uint8_t *dir, size_t dir_len,
                   const uint8_t *data, size_t len)
{
    struct stat directory_st;
    uint8_t record[VENA_RECORD_MAX + 1u];
    size_t record_len;
    size_t offset;
    int directory_fd = -1;
    int log_fd = -1;
    int result = -1;

    if (vena_state.stopped || vena_state.written >= VENA_PROCESS_CAP) {
        return -1;
    }
    if (dir == NULL || dir_len == 0 || (len != 0 && data == NULL) ||
        len > VENA_RECORD_MAX) {
        return -1;
    }
    // A write past RLIMIT_FSIZE can terminate the host with SIGXFSZ before
    // write returns. Reserve the entire line without changing signal handlers.
    struct rlimit limit;
    record_len = len + 1u;
    if (getrlimit(RLIMIT_FSIZE, &limit) != 0 ||
        record_len > VENA_PROCESS_CAP - vena_state.written ||
        vena_state.written + record_len > limit.rlim_cur) {
        vena_state.stopped = 1;
        return -1;
    }
    if (vena_open_directory(dir, dir_len, &directory_fd, &directory_st) != 0) {
        return -1;
    }
    if (vena_open_log(directory_fd, &directory_st, &log_fd) != 0) {
        close(directory_fd);
        return -1;
    }

    if (len != 0) {
        memcpy(record, data, len);
    }
    record[len] = '\n';
    offset = 0;
    while (offset < record_len) {
        ssize_t count = write(log_fd, record + offset, record_len - offset);
        if (count < 0) {
            if (errno == EINTR) {
                continue;
            }
            vena_state.stopped = 1;
            goto done;
        }
        if (count == 0) {
            vena_state.stopped = 1;
            goto done;
        }
        offset += (size_t)count;
        vena_state.written += (size_t)count;
    }
    result = 0;

done:
    if (log_fd >= 0 && close(log_fd) != 0) {
        result = -1;
    }
    if (directory_fd >= 0) {
        close(directory_fd);
    }
    return (int32_t)result;
}

// Apply the same physical ancestor check to the trusted external cache.
// No ownership or trace-specific permission requirements apply here.
int32_t vena_external_cache(const uint8_t *dir, size_t len) {
    if (!dir || !len || len == SIZE_MAX || dir[0] != '/' || memchr(dir, 0, len)) return 0;
    char *path = malloc(len + 1);
    if (!path) return 0;
    memcpy(path, dir, len);
    path[len] = 0;
    int fd = open(path, O_RDONLY | O_DIRECTORY | O_NOFOLLOW);
    free(path);
    if (fd < 0) return 0;
    struct stat st;
    int result = !fstat(fd, &st) && outside_checkout(fd, st);
    close(fd);
    return result;
}
