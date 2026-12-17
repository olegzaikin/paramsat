rm out_test*
timelim=300
pointslim=50
maxsolvertime=10
pcsfile="./kissat4.0.1_reduced.pcs"
cnfs_dir="./cnfs_easy"
for alg in Optuna-TPE Optuna-CMAwS Optuna-QMC
do
    echo $alg
    python3 ./bbo_param_solver.py ./kissat4.0.1_quiet $pcsfile $cnfs_dir -optalg=${alg} -seed=0 -maxpoints=${pointslim} -maxsolvertime=${maxsolvertime} -maxtime=$timelim &> out_test_${alg} &
    sleep 1
done 
for alg in NG-PortfolioDiscrete1+1 NG-DoubleFastGADiscrete1+1 NG-DiscreteBSO1+1 NG-DiscreteDoerr1+1
do
    echo $alg
    python3 ./bbo_param_solver.py ./kissat4.0.1_quiet $pcsfile $cnfs_dir -optalg=${alg} -seed=0 -maxpoints=${pointslim} -maxsolvertime=${maxsolvertime} -maxtime=$timelim &> out_test_${alg} &
    sleep 1
done
for alg in NG-DiagonalCMA NG-SVMMetaModel NG-NeuralMetaModel NG-RFMetaModel NG-RFMetaModelLogNormal
do
    echo $alg
    python3 ./bbo_param_solver.py ./kissat4.0.1_quiet $pcsfile $cnfs_dir -optalg=${alg} -seed=0 -maxpoints=${pointslim} -maxsolvertime=${maxsolvertime} -maxtime=$timelim &> out_test_${alg} &
    sleep 1
done
