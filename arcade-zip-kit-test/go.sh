#!/bin/bash
Q=/home/deano/fes-scratch/claude-arcade-zip
export DE25_RUN_DIR=$Q/kit/runs/$(date +%Y%m%d-%H%M%S); mkdir -p $DE25_RUN_DIR
/home/deano/lander-hilq/de25_pool.py --owner claude-arcade-zip --needs-video network --joined-kits --wait --wait-timeout 36000 --run -- $Q/kit/child.sh; rc=$?
echo "KIT-END rc=$rc kit=$(cat $DE25_RUN_DIR/claimed-kit 2>/dev/null) verdict=$(cat $DE25_RUN_DIR/verdict 2>/dev/null) run=$DE25_RUN_DIR"
