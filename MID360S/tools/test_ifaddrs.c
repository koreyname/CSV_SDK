#include <arpa/inet.h>
#include <ifaddrs.h>
#include <stdio.h>
#include <string.h>

/* Regression: Viewer 2.5.5 dereferences ifa_addr without a NULL check. */
int main(void) {
    for (int repeat = 0; repeat < 100; ++repeat) {
        struct ifaddrs *head = NULL;
        int missing = 0;
        int lidar_address = 0;
        int first_ipv4 = 1;
        if (getifaddrs(&head) != 0) {
            perror("getifaddrs");
            return 2;
        }
        for (struct ifaddrs *entry = head; entry; entry = entry->ifa_next) {
            if (!entry->ifa_addr) {
                fprintf(stderr, "FAIL: NULL address on %s\n", entry->ifa_name);
                ++missing;
                continue;
            }
            if (entry->ifa_addr->sa_family == AF_INET) {
                char ip[INET_ADDRSTRLEN];
                const struct sockaddr_in *address = (const void *)entry->ifa_addr;
                if (inet_ntop(AF_INET, &address->sin_addr, ip, sizeof ip)
                        && !strcmp(ip, "192.168.1.5")) {
                    ++lidar_address;
                }
                if (first_ipv4 && strcmp(ip, "192.168.1.5")) {
                    fprintf(stderr, "FAIL: default Viewer adapter would be %s\n", ip);
                    ++missing;
                }
                first_ipv4 = 0;
            }
        }
        freeifaddrs(head);
        if (missing || !lidar_address) {
            if (!lidar_address) fprintf(stderr, "FAIL: lidar host IP missing\n");
            return 1;
        }
    }
    puts("PASS: 100 enumerate/free cycles, no NULL addresses, lidar host IP retained");
    return 0;
}
