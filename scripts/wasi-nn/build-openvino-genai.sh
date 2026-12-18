#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
# SPDX-FileCopyrightText: Copyright The WasmEdge Authors
set -euo pipefail

# Build OpenVINO GenAI from source for platforms without a GenAI archive.
# The result copies the OpenVINO installation and adds GenAI and Tokenizers to
# it, the same layout as the GenAI archives.
# Usage: build-openvino-genai.sh <openvino-dir> [destination]
OPENVINOGEN_VERSION="2025.0.0.0"
OPENVINOGEN_COMMIT="e5cf8ce1cb68c56d833a4959d4afae5a0ee2996e"
OPENVINOGEN_REPO="https://github.com/openvinotoolkit/openvino.genai.git"
OPENVINO_DIR="${1:?Usage: build-openvino-genai.sh <openvino-dir> [destination]}"
DESTINATION="${2:-/root/openvino_genai}"
PYTHON3="${PYTHON3:-/opt/python/cp311-cp311/bin/python3}"

if [[ ! -f "${OPENVINO_DIR}/setupvars.sh" ]]; then
  echo "OpenVINO installation not found: ${OPENVINO_DIR}" >&2
  exit 1
fi
if [[ -e "${DESTINATION}" ]]; then
  echo "OpenVINO GenAI destination already exists: ${DESTINATION}" >&2
  exit 1
fi

TEMP_DIR=$(mktemp -d)
trap 'rm -rf "${TEMP_DIR}"' EXIT
SOURCE_DIR="${TEMP_DIR}/openvino.genai"
BUILD_DIR="${TEMP_DIR}/build"

echo "Building OpenVINO GenAI ${OPENVINOGEN_VERSION} against ${OPENVINO_DIR}"
git clone --depth 1 --branch "${OPENVINOGEN_VERSION}" \
  --recurse-submodules --shallow-submodules \
  "${OPENVINOGEN_REPO}" "${SOURCE_DIR}"
ACTUAL_COMMIT=$(git -C "${SOURCE_DIR}" rev-parse HEAD)
if [[ "${ACTUAL_COMMIT}" != "${OPENVINOGEN_COMMIT}" ]]; then
  echo "Unexpected OpenVINO GenAI commit: ${ACTUAL_COMMIT}" >&2
  exit 1
fi

cmake -S "${SOURCE_DIR}" -B "${BUILD_DIR}" -GNinja \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
  -DOpenVINO_DIR="${OPENVINO_DIR}/runtime/cmake" \
  -DPython3_EXECUTABLE="${PYTHON3}" \
  -DENABLE_PYTHON=OFF
cmake --build "${BUILD_DIR}" --target openvino_genai openvino_tokenizers

cp -a "${OPENVINO_DIR}" "${DESTINATION}"
for COMPONENT in core_genai core_genai_dev licensing_genai \
  openvino_tokenizers openvino_tokenizers_docs; do
  cmake --install "${BUILD_DIR}" --prefix "${DESTINATION}" \
    --component "${COMPONENT}"
done

echo "OpenVINO GenAI installed at ${DESTINATION}"
echo "# source ${DESTINATION}/setupvars.sh"
