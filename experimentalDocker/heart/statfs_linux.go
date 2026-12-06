//go:build linux

// SPDX-License-Identifier: Apache-2.0

package heart

import "syscall"

// diskUsedPercent is the share of the disk under path that is used, as df shows it.
func diskUsedPercent(path string) (float64, error) {
	var st syscall.Statfs_t
	if err := syscall.Statfs(path, &st); err != nil {
		return 0, err
	}
	total := float64(st.Blocks) * float64(st.Bsize)
	free := float64(st.Bavail) * float64(st.Bsize)
	used := total - float64(st.Bfree)*float64(st.Bsize)
	if used+free <= 0 {
		return 0, nil
	}
	return 100 * used / (used + free), nil
}
