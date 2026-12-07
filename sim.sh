#!/usr/bin/env bash
set -e
source "$(dirname "$0")/env.sh"
exec 9>run/simulator.lock
flock -n 9 || { echo 'Симулятор уже запущен'; exit 1; }
if pgrep -x px4 >/dev/null || pgrep -f '^gz sim (server|-)' >/dev/null; then
  echo 'Остановите предыдущий экземпляр симулятора'
  exit 1
fi
python3 -m lep.setup_scene "$@"
export GZ_SIM_RESOURCE_PATH="$PWD/run/packages:$GZ_SIM_RESOURCE_PATH"
export AMENT_PREFIX_PATH="$PWD/run/packages:$AMENT_PREFIX_PATH"
ros2 run tf2_ros static_transform_publisher --frame-id map --child-frame-id aruco_map &
tfpid=$!
trap 'kill "$tfpid" 2>/dev/null || true' EXIT
ros2 launch clover2_sim gz_simple.launch.py enable_main_camera:=true enable_front_camera:=true render_engine:=ogre enable_web_video_server:=false
