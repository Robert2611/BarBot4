// Placeholder for development builds. A release build sets the tag with
// -DFIRMWARE_VERSION=... (the release workflow does, and so does the native
// replay test). Don't stamp it by editing this file: the release wheel's
// version comes from git, and a changed file would change it (B-040).
#ifndef FIRMWARE_VERSION
#define FIRMWARE_VERSION "v99.99.99"
#endif
