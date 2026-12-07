#!/usr/bin/env bash
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1
source /opt/ros/jazzy/setup.bash
source "${CLOVER_WS:-$HOME/clover2-dev}/install/setup.bash"
export DISPLAY="${DISPLAY:-:0}"
export CLOVER2_GZ_SIM_RENDER_ENGINE=ogre
export PYTHONUNBUFFERED=1
export OPENBLAS_NUM_THREADS=1
mkdir -p run
