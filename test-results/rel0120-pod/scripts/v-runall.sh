#!/bin/bash
. $HOME/v-env.sh
cd $R; stamp start > $L/run-all.out; ./run-all-tests.sh >> $L/run-all.out 2>&1; echo "rc=$?" >> $L/run-all.out; stamp end >> $L/run-all.out
