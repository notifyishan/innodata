#!/bin/bash
set -euo pipefail
cd /app
git apply --check /solution/solution.patch
git apply /solution/solution.patch
