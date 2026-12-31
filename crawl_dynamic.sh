#!/bin/sh
exec python -m dynamic.crawler @config/dynamic_flags.txt "$@"
