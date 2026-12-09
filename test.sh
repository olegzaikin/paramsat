timelim=300
pointslim=60
pcsfile="./kissat4.0.1_reduced.pcs"
for alg in Optuna-TPE Optuna-CMA Optuna-CMAwM Optuna-CMAwS Optuna-QMC
do
    echo $alg
    python3 ./bbo_param_solver.py ./kissat4.0.1_quiet $pcsfile ./cnfs_easy/ -optalg=${alg} -seed=0 -maxpoints=${pointslim} -maxtime=$timelim &> out_test_${alg} &
    sleep 1
done 
for alg in NG-Discrete1+1 NG-PortfolioDiscrete1+1 NG-DoubleFastGADiscrete1+1 NG-AdaptiveDiscrete1+1 NG-DiscreteBSO1+1 NG-DiscreteDoerr1+1
do
    echo $alg
    python3 ./bbo_param_solver.py ./kissat4.0.1_quiet $pcsfile ./cnfs_easy/ -optalg=${alg} -seed=0 -maxpoints=${pointslim} -maxtime=$timelim &> out_test_${alg} &
    sleep 1
done
for alg in NG-DiagonalCMA NG-IohTuned NG-SVMMetaModel NG-NeuralMetaModel NG-MetaModel NG-Opt NG-RFMetaModel NG-RFMetaModelLogNormal
do
    echo $alg
    python3 ./bbo_param_solver.py ./kissat4.0.1_quiet $pcsfile ./cnfs_easy/ -optalg=${alg} -seed=0 -maxpoints=${pointslim} -maxtime=$timelim &> out_test_${alg} &
    sleep 1
done
