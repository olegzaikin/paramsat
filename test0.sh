timelim=120
pointslim=20
pcsfile="./kissat4.0.1_reduced.pcs"
alg="Optuna-TPE"
cnfs_dir="./cnfs_easy/"
python3 ./bbo_param_solver.py ./kissat4.0.1_quiet $pcsfile $cnfs_dir -optalg=${alg} -seed=0 -maxpoints=${pointslim} -maxtime=$timelim
