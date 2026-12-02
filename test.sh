timelim=300
pointslim=60
pcsfile="./kissat4.0.1_reduced_new.pcs"
for alg in Optuna-TPE Optuna-HillClimbing Optuna-CatCMA Optuna-DE Nevergrad-PortfolioDiscreteOnePlusOne Nevergrad-DiscreteOnePlusOne
do
    echo $alg
    python3 ./bbo_param_solver.py ./kissat4.0.1_quiet $pcsfile ./cnfs_easy/ -optalg=${alg} -seed=0 -maxpoints=${pointslim} -maxtime=$timelim &> out_test_${alg} &
    sleep 1
done 
