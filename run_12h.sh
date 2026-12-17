rm out_NG*
rm out_Optuna*
timelim=43200
pointslim=100000
maxsolvertime=10
pcsfile="./kissat4.0.1_reduced.pcs"
cnfs_dir="./cnfs_easy"
for alg in Optuna-TPE Optuna-CMAwS Optuna-QMC
do
    echo $alg
    python3 ./bbo_param_solver.py ./kissat4.0.1_quiet $pcsfile $cnfs_dir -optalg=${alg} -seed=0 -maxpoints=${pointslim} -maxsolvertime=${maxsolvertime} -maxtime=$timelim &> out_${alg} &
    sleep 1
done 
for alg in NG-PortfolioDiscrete1+1 NG-DoubleFastGADiscrete1+1 NG-DiscreteBSO1+1 NG-DiscreteDoerr1+1
do
    echo $alg
    python3 ./bbo_param_solver.py ./kissat4.0.1_quiet $pcsfile $cnfs_dir -optalg=${alg} -seed=0 -maxpoints=${pointslim} -maxsolvertime=${maxsolvertime} -maxtime=$timelim &> out_${alg} &
    sleep 1
done
for alg in NG-DiagonalCMA NG-SVMMetaModel NG-NeuralMetaModel NG-RFMetaModel NG-RFMetaModelLogNormal
do
    echo $alg
    python3 ./bbo_param_solver.py ./kissat4.0.1_quiet $pcsfile $cnfs_dir -optalg=${alg} -seed=0 -maxpoints=${pointslim} -maxsolvertime=${maxsolvertime} -maxtime=$timelim &> out_${alg} &
    sleep 1
done
