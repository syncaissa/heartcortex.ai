//go:build !linux

// SPDX-License-Identifier: Apache-2.0

package heart

import "errors"

func diskUsedPercent(string) (float64, error) { return 0, errors.New("not measured on this platform") }
