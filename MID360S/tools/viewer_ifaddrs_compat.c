#define _GNU_SOURCE
#include <arpa/inet.h>
#include <dlfcn.h>
#include <errno.h>
#include <ifaddrs.h>
#include <pthread.h>
#include <sys/socket.h>

/* Viewer 2.5.5 assumes every getifaddrs entry has an address. Linux TUN
 * interfaces can legitimately return NULL. Mark only these entries as
 * AF_UNSPEC, which the Viewer already skips. Preserve the original list
 * allocation and restore its NULL pointers before libc frees it. */
static struct sockaddr unspecified_address = { .sa_family = AF_UNSPEC };
static int (*native_getifaddrs)(struct ifaddrs **);
static void (*native_freeifaddrs)(struct ifaddrs *);
static pthread_once_t resolve_once = PTHREAD_ONCE_INIT;

static void resolve_native(void) {
    native_getifaddrs = dlsym(RTLD_NEXT, "getifaddrs");
    native_freeifaddrs = dlsym(RTLD_NEXT, "freeifaddrs");
}

int getifaddrs(struct ifaddrs **result) {
    pthread_once(&resolve_once, resolve_native);
    if (!native_getifaddrs || !native_freeifaddrs) {
        errno = ENOSYS;
        return -1;
    }
    int status = native_getifaddrs(result);
    if (status == 0) {
        struct ifaddrs *first_ipv4 = NULL;
        struct ifaddrs *lidar_ipv4 = NULL;
        struct in_addr lidar_ip;
        inet_pton(AF_INET, "192.168.1.5", &lidar_ip);
        for (struct ifaddrs *entry = *result; entry; entry = entry->ifa_next) {
            if (!entry->ifa_addr) entry->ifa_addr = &unspecified_address;
            if (entry->ifa_addr->sa_family == AF_INET) {
                const struct sockaddr_in *address = (const void *)entry->ifa_addr;
                if (!first_ipv4) first_ipv4 = entry;
                if (address->sin_addr.s_addr == lidar_ip.s_addr) lidar_ipv4 = entry;
            }
        }
        /* Keep every adapter available, but put the lidar IPv4 address first.
         * Swap payloads only: libc retains its original allocation and links. */
        if (first_ipv4 && lidar_ipv4 && first_ipv4 != lidar_ipv4) {
            struct ifaddrs saved = *first_ipv4;
            *first_ipv4 = *lidar_ipv4;
            first_ipv4->ifa_next = saved.ifa_next;
            saved.ifa_next = lidar_ipv4->ifa_next;
            *lidar_ipv4 = saved;
        }
    }
    return status;
}

void freeifaddrs(struct ifaddrs *head) {
    pthread_once(&resolve_once, resolve_native);
    for (struct ifaddrs *entry = head; entry; entry = entry->ifa_next) {
        if (entry->ifa_addr == &unspecified_address) entry->ifa_addr = NULL;
    }
    if (native_freeifaddrs) native_freeifaddrs(head);
}
