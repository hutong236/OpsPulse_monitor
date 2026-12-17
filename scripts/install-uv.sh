#!/usr/bin/env bash
# 安装锁定的 uv 0.13.17。校验发布资产的 SHA256，不使用会申请缓存权限的 setup action。
set -euo pipefail

version="0.13.17"
asset="uv-x86_64-unknown-linux-gnu.tar.gz"
expected="aed32e5d7f83da8d91dc5cd266791282eb2c4d0393ae825d26786d1cf72ac55c"
url="https://github.com/astral-sh/uv/releases/download/${version}/${asset}"
dest="${UV_INSTALL_DIR:-${HOME}/.local/bin}"

tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

curl -fsSL "$url" -o "${tmpdir}/${asset}"
echo "${expected}  ${tmpdir}/${asset}" | sha256sum -c -
tar -xzf "${tmpdir}/${asset}" -C "$tmpdir"

mkdir -p "$dest"
found=0
while IFS= read -r -d '' bin; do
  install -m 0755 "$bin" "${dest}/$(basename "$bin")"
  found=1
done < <(find "$tmpdir" -type f \( -name uv -o -name uvx \) -print0)

if [[ "$found" -ne 1 ]]; then
  echo "uv 压缩包里没有 uv 或 uvx" >&2
  exit 1
fi

"${dest}/uv" --version
"${dest}/uvx" --version

if [[ -n "${GITHUB_PATH:-}" ]]; then
  echo "$dest" >> "$GITHUB_PATH"
fi
