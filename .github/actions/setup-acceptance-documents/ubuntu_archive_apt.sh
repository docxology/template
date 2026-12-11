#!/usr/bin/env bash
# Use the runner's signed Ubuntu archive sources for these document packages.
# Keep the other runner sources and their existing index files in place.
exec sudo -n apt-get \
  -o Dir::Etc::SourceList=/etc/apt/sources.list.d/ubuntu.sources \
  -o Dir::Etc::SourceParts=/dev/null \
  -o APT::Get::List-Cleanup=false \
  -o Acquire::Retries=1 \
  -o Acquire::http::Timeout=20 \
  -o Acquire::https::Timeout=20 \
  "$@"
