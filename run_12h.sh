timelim=43200
pointslim=10000
pcsfile="./kissat4.0.1_reduced.pcs"
source /home/oleg/myenv/bin/activate
for alg in Optuna-TPE Optuna-CMA Optuna-CMAwM Optuna-CMAwS Optuna-QMC Optuna-DE Nevergrad-PortfolioDiscreteOnePlusOne Nevergrad-DiscreteOnePlusOne
do
    echo $alg
    python3 ./bbo_param_solver.py ./kissat4.0.1_quiet $pcsfile ./cnfs_easy/ -optalg=${alg} -seed=0 -maxpoints=${pointslim} -maxtime=$timelim &> out_12h_${alg} &
    sleep 1
done 
for alg in Nevergrad-DoubleFastGADiscreteOnePlusOne Nevergrad-AdaptiveDiscreteOnePlusOne Nevergrad-DiscreteBSOOnePlusOne Nevergrad-DiscreteDoerrOnePlusOne
do
    echo $alg
    python3 ./bbo_param_solver.py ./kissat4.0.1_quiet $pcsfile ./cnfs_easy/ -optalg=${alg} -seed=0 -maxpoints=${pointslim} -maxtime=$timelim &> out_12h_${alg} &
    sleep 1
done
