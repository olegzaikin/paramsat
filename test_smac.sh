timelim=300
pointslim=60
pcsfile="./kissat4.0.1_reduced.pcs"
python3 ./bbo_param_solver.py ./kissat4.0.1_quiet $pcsfile ./cnfs_easy/ -optalg="Optuna-SMAC" -seed=0 -maxpoints=${pointslim} -maxtime=$timelim
