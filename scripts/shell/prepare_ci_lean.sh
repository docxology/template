#!/usr/bin/env bash
# Prepare the exact Elan launcher and Lean compiler used by the hosted checks.
set -euo pipefail

case "$(uname -s):$(uname -m)" in
    Linux:x86_64)
        elan_asset=elan-x86_64-unknown-linux-gnu
        elan_id=529114798
        elan_size=4996571
        elan_digest=42b94d4244e8353142c456ec0e4ca6528fd898a6c604d4059f494e706e431f63
        compiler_asset=lean-4.35.0-linux
        compiler_id=634574462
        compiler_size=594481375
        compiler_digest=7289597a44543246c9227b8cae501767e095ce17f6d448b95fc4a8dc97268f6d
        lean_digest=bf8d54e4714cc4b03d3f6bb34c83b7202b87e49c8bfcbff6895c085bb90ceb38
        lake_digest=8ba83c98f76562d03b8dbc33f1057151ba6cbb121679dde76b2260ccc90495e1
        checksum=(sha256sum)
        ;;
    Darwin:arm64)
        elan_asset=elan-aarch64-apple-darwin
        elan_id=529120756
        elan_size=2190845
        elan_digest=7ad829861392c718dfebde3a83b5c8508df47be02af68894b094b0b3952616e5
        compiler_asset=lean-4.35.0-darwin_aarch64
        compiler_id=634574458
        compiler_size=570422530
        compiler_digest=c0c6f34f35ba1dcc5c4a5fd106fefab9eb5e8469712624dd2c868d51b63177c2
        lean_digest=d1d9c26a539f54fe839d2aa7760bf1ac1dd76a30b26e2c9684bebf2900038fcf
        lake_digest=d2d63c80ca10bd2cc9557d11d59221b95c6eefb078c9652a11ef887ab8a068a5
        checksum=(shasum -a 256)
        ;;
    *)
        printf '%s\n' 'The pinned CI Lean assets require Linux x86_64 or Darwin arm64.' >&2
        exit 1
        ;;
esac

pin=leanprover/lean4:v4.35.0
test "$(< projects/templates/template_active_inference/lean/lean-toolchain)" = "$pin"
test "$(< projects/templates/template_formal/formal/lean/lean-toolchain)" = "$pin"
elan_home="$HOME/.elan"
toolchains="$elan_home/toolchains"
[[ ! -L $elan_home && ! -L $toolchains ]]

work=$(mktemp -d "$RUNNER_TEMP/ci-lean.XXXXXX")
stage=
cleanup() {
    rm -rf -- "$work"
    if [[ -n $stage ]]; then rm -rf -- "$stage"; fi
}
trap cleanup EXIT

download() {
    local archive=$1 size=$2 digest=$3 max_time=$4
    shift 4
    curl --disable --fail --silent --show-error --location --max-redirs 5 \
        --proto '=https' --proto-redir '=https' --retry 2 --retry-max-time "$((2 * max_time))" \
        --connect-timeout 15 --max-time "$max_time" --max-filesize "$size" \
        --output "$archive" "$@" &&
        [[ $(wc -c < "$archive") -eq $size ]] &&
        printf '%s  %s\n' "$digest" "$archive" | "${checksum[@]}" --check --status
}

fetch_archive() {
    local archive=$1 size=$2 digest=$3 max_time=$4 api=$5 tag=$6
    local api_headers=(--header 'Accept: application/octet-stream')
    if [[ -n ${GH_TOKEN:-} ]]; then
        # Authenticate only the API asset request; signed redirect hosts must
        # never receive the token.
        api_headers=(--header "Authorization: Bearer ${GH_TOKEN}" "${api_headers[@]}")
    fi
    if ! download "$archive" "$size" "$digest" "$max_time" "${api_headers[@]}" "$api"; then
        download "$archive" "$size" "$digest" "$max_time" "$tag" || {
            printf 'Could not retrieve verified CI archive %s.\n' "$archive" >&2
            return 1
        }
    fi
}

elan_archive="$work/elan.tar.gz"
fetch_archive "$elan_archive" "$elan_size" "$elan_digest" 40 \
    "https://api.github.com/repos/leanprover/elan/releases/assets/$elan_id" \
    "https://github.com/leanprover/elan/releases/download/v4.2.4/$elan_asset.tar.gz"
[[ $(tar -tzf "$elan_archive") == elan-init ]]
tar -xOzf "$elan_archive" -- elan-init > "$work/elan-init"
chmod 0700 "$work/elan-init"
ELAN_HOME="$elan_home" "$work/elan-init" -y --no-modify-path --default-toolchain none

# Elan encodes the version-qualified remote name as this physical directory.
# The hosted execution account copies the complete toolchains tree.
compiler="$toolchains/leanprover--lean4---v4.35.0"
compiler_archive="$work/$compiler_asset.tar.zst"
stamp=.template-lean-archive-sha256

verify_compiler() {
    local candidate=$1
    [[ -d $candidate && ! -L $candidate && -d $candidate/bin && ! -L $candidate/bin &&
        -f $candidate/bin/lean && ! -L $candidate/bin/lean && -x $candidate/bin/lean &&
        -f $candidate/bin/lake && ! -L $candidate/bin/lake && -x $candidate/bin/lake ]] &&
        printf '%s  %s\n' \
            "$lean_digest" "$candidate/bin/lean" "$lake_digest" "$candidate/bin/lake" | "${checksum[@]}" --check --status
}

if [[ ! -e $compiler && ! -L $compiler ]]; then
    fetch_archive "$compiler_archive" "$compiler_size" "$compiler_digest" 420 \
        "https://api.github.com/repos/leanprover/lean4/releases/assets/$compiler_id?download=1" \
        "https://github.com/leanprover/lean4/releases/download/v4.35.0/$compiler_asset.tar.zst"
    mkdir -p -- "$toolchains"
    stage=$(mktemp -d "$toolchains/.template-lean.XXXXXX")
    if [[ $compiler_asset == *-linux ]]; then
        tar --zstd --extract --file "$compiler_archive" --directory "$stage" --no-same-owner
    else
        zstd -q -d -c -- "$compiler_archive" | tar -xf - -C "$stage" --no-same-owner
    fi
    candidate="$stage/$compiler_asset"
    verify_compiler "$candidate"
    printf '%s\n' "$compiler_digest" > "$candidate/$stamp"
    if [[ $compiler_asset == *-linux ]]; then
        mv --no-clobber --no-target-directory -- "$candidate" "$compiler"
    else
        .venv/bin/python -I -B -c 'import os, sys; os.rename(sys.argv[1], sys.argv[2])' "$candidate" "$compiler"
    fi
fi

if ! verify_compiler "$compiler" || [[ ! -f $compiler/$stamp || -L $compiler/$stamp ]] ||
    [[ $(< "$compiler/$stamp") != "$compiler_digest" ]]; then
    printf '%s\n' 'Existing Lean compiler slot lacks the exact verified release bytes.' >&2
    exit 1
fi
version=$("$compiler/bin/lean" --version)
[[ $version == 'Lean (version 4.35.0,'* ]]
printf '%s\n' "$version"
