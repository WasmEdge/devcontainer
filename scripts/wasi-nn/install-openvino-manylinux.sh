#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
# SPDX-FileCopyrightText: Copyright The WasmEdge Authors
set -euo pipefail

# Install the OpenVINO RHEL 8 archive, which supports manylinux_2_28.
# Usage: install-openvino-manylinux.sh [destination]
OPENVINO_ARCHIVE="openvino_toolkit_rhel8_2025.0.0.17942.1f68be9f594_x86_64"
OPENVINO_URL="https://storage.openvinotoolkit.org/repositories/openvino/packages/2025.0/linux/${OPENVINO_ARCHIVE}.tgz"
OPENVINO_SHA256="ceb682a4df4b8a86157686902ebc31fc4927849a708b0b8bb111d475c2a9eccb"
DESTINATION="${1:-/root/openvino}"

if [[ "$(uname -m)" != "x86_64" ]]; then
  echo "The OpenVINO RHEL 8 archive is only available for x86_64" >&2
  exit 1
fi
if [[ -e "${DESTINATION}" ]]; then
  echo "OpenVINO destination already exists: ${DESTINATION}" >&2
  exit 1
fi

TEMP_DIR=$(mktemp -d)
trap 'rm -rf "${TEMP_DIR}"' EXIT

echo "Installing OpenVINO from ${OPENVINO_ARCHIVE} to ${DESTINATION}"
curl -fL --retry 3 "${OPENVINO_URL}" -o "${TEMP_DIR}/${OPENVINO_ARCHIVE}.tgz"
echo "${OPENVINO_SHA256}  ${TEMP_DIR}/${OPENVINO_ARCHIVE}.tgz" | sha256sum -c -
tar -xzf "${TEMP_DIR}/${OPENVINO_ARCHIVE}.tgz" -C "${TEMP_DIR}"
mkdir -p "$(dirname "${DESTINATION}")"
mv "${TEMP_DIR}/${OPENVINO_ARCHIVE}" "${DESTINATION}"

echo "OpenVINO installed at ${DESTINATION}"
echo "# source ${DESTINATION}/setupvars.sh"
