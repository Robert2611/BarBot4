// Placeholder for development builds. A release build sets the tag with
// -DFIRMWARE_VERSION=... (the release workflow does, and so does the native
// replay test). Don't stamp it by editing this file: the release wheel's
// version comes from git, and a changed file would change it (B-040).
#ifndef FIRMWARE_VERSION
#define FIRMWARE_VERSION "v99.99.99"
#endif

// The commit the firmware was built from (B-042), the full hash. The release
// workflow defines it with -DFIRMWARE_COMMIT=...; a local build has none.
// GetFirmwareCommit reports its first hex digits (firmwareCommitToLong).
#ifndef FIRMWARE_COMMIT
#define FIRMWARE_COMMIT ""
#endif
