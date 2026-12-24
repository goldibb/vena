// Descriptor-relative I/O only. Blood owns traversal, matching and policy.
// -1 I/O or invalid input, -2 buffer too small, -3 repository boundary.
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static int32_t list_entries(int fd, dev_t device, uint8_t *out, size_t cap) {
    DIR *dir = fdopendir(fd);
    if (!dir) { close(fd); return -1; }
    int32_t result = -1;
    // Resolve the control file by its actual filesystem lookup semantics.
    // readdir can return different spelling on case-insensitive volumes.
    struct stat rules;
    if (!cap) { closedir(dir); return -2; }
    if (fstatat(fd, ".gitignore", &rules, AT_SYMLINK_NOFOLLOW) == 0) {
        if (!S_ISREG(rules.st_mode) || rules.st_nlink != 1 || rules.st_dev != device) {
            closedir(dir);
            return -1;
        }
        out[0] = 1;
    } else if (errno == ENOENT) {
        out[0] = 0;
    } else {
        closedir(dir);
        return -1;
    }
    size_t pos = 1;
    for (;;) {
        errno = 0;
        struct dirent *entry = readdir(dir);
        if (!entry) {
            if (!errno) result = (int32_t)pos;
            break;
        }
        const char *name = entry->d_name;
        if (!strcmp(name, ".") || !strcmp(name, "..")) continue;
        struct stat st;
        if (fstatat(fd, name, &st, AT_SYMLINK_NOFOLLOW)) break;
        size_t n = strlen(name) + 1;
        if (cap - pos <= n) { result = -2; break; }
        out[pos++] = st.st_dev != device ? 'x' : S_ISDIR(st.st_mode) ? 'd' :
                     S_ISREG(st.st_mode) && st.st_nlink == 1 ? 'f' : 'x';
        memcpy(out + pos, name, n);
        pos += n;
    }
    return closedir(dir) ? -1 : result;
}

static int32_t read_regular(int dir, const char *name, dev_t device, uint8_t *out, size_t cap) {
    struct stat st;
    if (fstatat(dir, name, &st, AT_SYMLINK_NOFOLLOW) || !S_ISREG(st.st_mode) ||
        st.st_nlink != 1 || st.st_dev != device) return -1;
    // A short file buffer carries the required capacity, saturated at
    // UINT32_MAX. Never open or read an oversized file to measure it.
    if (st.st_size > (off_t)cap) {
        uint32_t needed = st.st_size > UINT32_MAX ? UINT32_MAX : (uint32_t)st.st_size;
        if (cap >= 4) {
            for (unsigned i = 0; i < 4; ++i) out[i] = (uint8_t)(needed >> (8 * i));
        }
        return -2;
    }
    int fd = openat(dir, name, O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return -1;
    struct stat actual;
    int32_t result = -1;
    if (fstat(fd, &actual) || !S_ISREG(actual.st_mode) || actual.st_nlink != 1 ||
        actual.st_dev != device || actual.st_ino != st.st_ino) goto done;
    size_t pos = 0;
    while (pos < cap) {
        ssize_t n = read(fd, out + pos, cap - pos);
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) goto done;
        if (!n) break;
        pos += n;
    }
    if (fstat(fd, &actual) || actual.st_size != st.st_size || (off_t)pos != st.st_size) goto done;
    result = (int32_t)pos;
done:
    return close(fd) ? -1 : result;
}

int32_t vena_scan(const uint8_t *path, size_t len, int32_t listing, uint8_t *out, size_t cap) {
    if (len > 65536 || cap > INT32_MAX || (len && (!path || memchr(path, 0, len)))) return -1;
    char *copy = malloc(len + 1);
    if (!copy) return -1;
    if (len) memcpy(copy, path, len);
    copy[len] = 0;
    int fd = open(".", O_RDONLY | O_DIRECTORY);
    int32_t result = -1;
    struct stat root, st;
    if (fd < 0 || fstat(fd, &root)) goto done;
    char *part = copy;
    while (*part) {
        char *slash = strchr(part, '/');
        if (slash) *slash = 0;
        if (!*part || !strcmp(part, ".") || !strcmp(part, "..")) goto done;
        if (!slash && !listing) {
            result = read_regular(fd, part, root.st_dev, out, cap);
            goto done;
        }
        int next = openat(fd, part, O_RDONLY | O_DIRECTORY | O_NOFOLLOW);
        if (next < 0) goto done;
        close(fd);
        fd = next;
        if (fstat(fd, &st) || st.st_dev != root.st_dev) goto done;
        if (!fstatat(fd, ".git", &st, AT_SYMLINK_NOFOLLOW)) {
            if (listing && !slash) result = -3;
            goto done;
        }
        if (errno != ENOENT) goto done;
        if (!slash) break;
        part = slash + 1;
    }
    if (listing) {
        result = list_entries(fd, root.st_dev, out, cap);
        fd = -1;
    }
done:
    if (fd >= 0) close(fd);
    free(copy);
    return result;
}
