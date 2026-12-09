# Created on: 11 Jan 2022
# Author: Oleg Zaikin
# E-mail: zaikin.icc@gmail.com
#
# Given a SAT solver's input parameters and a CNF, find a better set of
# parameters' values via blackbox optimization algorithms.
#
# Example:
#   python3 ./bbo_param_solver.py ./kissat4 ./kissat4.pcs ./cnfs/ -seed=1
# 
# By default the script works in the estimating mode, where new points are generated
# and processed until a stopping criterion is reached.
#========================================================================================

script_name = "bbo_param_solver.py"
version = '0.3.0'

# Trajectory-preserving threshold:
BOUND_MULTIPLIER_LOW = 1.0
# Like in SMAC3, let the point be 20% worse than the current best point:
BOUND_MULTIPLIER_HIGH = 1.2
# A penalty coefficient for interrupted CNFs and points:
CNF_PENALTY_INTERR = 10 # PAR10 as in ParamILS and SMAC

import sys
import glob
import os
import time
import random
import copy
import math
import string
import subprocess
from enum import Enum
from datetime import datetime
import numpy as np
import types
import hashlib
import optuna
import optuna.distributions
import optuna.trial
import optunahub
import nevergrad

optuna_optimizer = None
optuna_trial = None
nevergrad_trial = None
nevergrad_optimizer = None

# Point status:
class PointStatus(Enum):
    GENERATED = 0 # a point is generated
    STARTED = 1 # a point is generated and the calculation is started on it
    FINISHED = 2 # a point is calculated on all instances
    INTERRUPTED = 3 # a point is calculated, but on at least one instance the SAT solver was interrupted

# Point result:
class PointResult:
  status : PointStatus
  value : float
  def __init__(self, status=PointStatus.GENERATED, value=None):
    self.status = status
    self.value = value

# Solver's parameter:
class Param:
  name : str
  default : int
  values : list
  type : str
  def __init__(self):
    self.name = ''
    self.default = -1
    self.values = []
    self.type = "ordinal"
  def __str__(self):
    s = self.name + ' type : ' + self.type + ' ; default : ' + str(self.default) + ' ; values : ['
    for x in self.values:
       s += str(x) + ' '
    return s[:-1] + ']'

# Input options:
class Options:
	solver_name : str
	opt_alg : str
	def_point_time : float
	max_points : int
	max_wall_time : float
	max_solver_time : float
	seed : int
	def __init__(self):
		self.solver_name = ''
		self.opt_alg = 'Optuna-TPE'
		self.def_point_time = -1
		self.max_points = 1000
		self.max_wall_time = 86400
		self.max_solver_time = -1
		self.seed = 0
	def __str__(self):
		assert(len(self.opt_alg) > 0)
		s = '' +\
    'solver_name     : ' + self.solver_name + '\n' +\
    'opt_alg         : ' + self.opt_alg + '\n' +\
    'def_point_time  : ' + str(self.def_point_time) + '\n' +\
		'max_points      : ' + str(self.max_points) + '\n' +\
		'max_wall_time   : ' + str(self.max_wall_time) + '\n' +\
		'max_solver_time : ' + str(self.max_solver_time) + '\n' +\
		'seed            : ' + str(self.seed)
		return s
	def read(self, argv) :
		for p in argv:
			if '-optalg=' in p:
				tmp = p.split('-optalg=')[1]
				tmp = tmp.replace("'", "")
				self.opt_alg = tmp.replace('"', '')
				assert(self.opt_alg in ["Optuna-TPE", "Optuna-CMA", "Optuna-CMAwM", "Optuna-CMAwS", "Optuna-QMC",\
                                "NG-PortfolioDiscrete1+1",\
                                "NG-Discrete1+1",\
                                "NG-DoubleFastGADiscrete1+1",\
                                "NG-AdaptiveDiscrete1+1",\
                                "NG-DiscreteBSO1+1",\
                                "NG-DiscreteDoerr1+1",\
                                "NG-DiagonalCMA",\
                                "NG-IohTuned",\
                                "NG-Opt",\
                                "NG-SVMMetaModel",\
                                "NG-NeuralMetaModel",\
                                "NG-MetaModel",\
                                "NG-RFMetaModel",\
                                "NG-RFMetaModelLogNormal"
                                ])
			if '-defobj=' in p:
				self.def_point_time = math.ceil(float(p.split('-defobj=')[1]))
			if '-maxpoints=' in p:
				self.max_points = math.ceil(float(p.split('-maxpoints=')[1]))
			if '-maxtime=' in p:
				self.max_wall_time = math.ceil(float(p.split('-maxtime=')[1]))
			if '-maxsolvertime=' in p:
				self.max_solver_time = math.ceil(float(p.split('-maxsolvertime=')[1]))
			if '-seed=' in p:
				self.seed = int(p.split('-seed=')[1])
		assert(self.max_points > 0)
		assert(self.max_wall_time > 0)

def print_usage():
  print('Usage : ' + script_name + ' solver solver-parameters cnfs-dir [Options]')
  print('  Options :\n' +\
  '  -optalg=[Optuna-TPE, Optuna-CMA, Optuna-CMAwM,' + '\n' +\
  '           Optuna-CMAwS, Optuna-QMC,' + '\n' +\
  '           NG-Discrete1+1, NG-PortfolioDiscrete1+1, NG-DoubleFastGADiscrete1+1,' + '\n' +\
  '           NG-AdaptiveDiscrete1+1, NG-DiscreteBSO1+1, NG-DiscreteDoerr1+1,' + '\n' +\
  '           NG-DiagonalCMA, NG-IohTuned, NG-Opt' + '\n' +\
  '           NG-SVMMetaModel, NG-NeuralMetaModel' + '\n' +\
  '           NG-MetaModel"]' + '\n' +\
  '     (default : "Optuna-TPE") type of optimization algorithm' + '\n' +\
  '  -defobj=<float>        - (default : -1)    objective funtion value for the default point' + '\n' +\
  '  -maxpoints=<int>       - (default : 1000)  maximum number of points to process' + '\n' +\
  '  -maxtime=<int>         - (default : 86400) maximum script wall time' + '\n' +\
  '  -maxsolvertime=<int>   - (default : -1)    maximum SAT solver runtime' + '\n' +\
  '  -seed=<int>            - (default : 0)     seed for pseudorandom generator' + '\n' +\
  '  --solving              - (default : off)   solving mode' + '\n')

# Read SAT solver's parameters.
# Example:
# backbone {0, 1, 2}[1]
# backbonerounds ordinal {1, 100, 100000, 10000000, 2147483647}[100]
def read_pcs(param_file_name : str):
  params = []
  with open(param_file_name, 'r') as param_file:
    lines = param_file.read().splitlines()
    for line in lines:
      assert('{' in line)
      assert('}' in line)
      assert('[' in line)
      assert(']' in line)
      words = line.strip().split(' ')
      assert(len(words) > 2)
      prm = Param()
      prm.name = words[0]
      # ordinal by default, but can be changed to categorical
      if words[1] == 'categorical':
        prm.type = 'categorical'
      defstr = line.split('[')[1].split(']')[0]
      assert(defstr.lstrip('-').isnumeric())
      prm.default = int(defstr)
      lst = line.split('{')[1].split('}')[0].replace(' ', '')
      valuesstr = lst.split(',')
      assert(len(lst) >= 2)
      for x in valuesstr:
        assert(x.lstrip('-').isnumeric())
        prm.values.append(int(x))
      assert(len(prm.values) >= 2)
      for val in prm.values:
        assert(isinstance(val, int))
      assert(prm.default in prm.values)
      assert(prm.values[0] <= prm.default <= prm.values[-1])
      params.append(prm)
  assert(len(params) > 0)
  return params

# Parse a CDCL solver's log:
def parse_cdcl_result(cdcl_log : str):
	t = 0
	sat = -1
	lines = cdcl_log.split('\n')
	for line in lines:
		if 'c process-time' in line:
			words = line.split()
			assert(len(words) >= 4)
			assert(words[-1] == 'seconds')
			t = float(words[-2])
		if 's SATISFIABLE' in line:
			sat = 1
		elif 's UNSATISFIABLE' in line:
			sat = 2
	if sat == -1 and t <= 0:
		print('WARNING. Invalid solver output:')
		print(cdcl_log)
	assert(t >= 0)
	return t, sat

# Kill a solver:
def kill_solver(solver_name : str):
  assert(solver_name != '')
  # Form a command line to kill all solver species:
  print('Killing solver ' + solver_name)
  sys_str = 'killall -9 ' + solver_name.replace('./','')
  subprocess.run(sys_str, shell=True)
  time.sleep(1)

# Create a copy of a given solver to kill the latter safely:
def create_solver_copy(solver_name : str, random_str : str):
  new_solver_name = solver_name + '_' + random_str
  print("Creating solver " + new_solver_name)
  sys_str = 'cp ' + solver_name + ' ' + new_solver_name
  subprocess.run(sys_str, shell=True)
  return new_solver_name

# Get a point (array of values) from Optuna trial:
def point_from_optuna_trial(optuna_trial, params : list):
  #return [optuna_trial.params[p.name] for p in params]
  result = []
  for p in params:
    assert(p.type == 'categorical' or p.type == 'ordinal')
    val = optuna_trial.params[p.name]
    #print('val : ' + str(val))
    #print(str(p))
    if p.type == 'ordinal':
      val = p.values[val]     # index → PCS value
    result.append(val)
  assert(len(result) > 0)
  return result

# Generate new points via ask-tell interface:
def ask_point(params : list, op : Options):
  # Here are only global variables which are changed in this function: 
  global skipped_points_num
  global generated_points
  global optuna_optimizer
  global optuna_trial
  global nevergrad_optimizer
  global nevergrad_trial
  assert(len(best_point) == len(params))
  new_point = None
  if 'Optuna' in op.opt_alg:
    # Check whether Optuna initializatoin was done:
    assert(type(optuna_optimizer) != types.NoneType)
    # Take a new point from Optuna.
    # Some Optuna algorithms (e.g. HillCLimbing) can return the same point again.
    # In this case tell the Optuna that this point is pruned 
    # (this will not erease the existing result for this point).
    # That is why a loop is used here:
    while True:
      optuna_trial = optuna_optimizer.ask(optuna_search_space)
      pnt = point_from_optuna_trial(optuna_trial, params)
      assert(len(pnt) == len(params))
      point_tuple = tuple(pnt)
      if point_tuple in generated_points:
        # The same point again, skip it.
        # Here tell() is needed since each ask() must be paired with tell():
        optuna_optimizer.tell(optuna_trial, state=optuna.trial.TrialState.PRUNED)
        skipped_points_num += 1
        #print('Same point again, skip it.')
      else:
        new_point = pnt
        break
  elif op.opt_alg.startswith('NG'):
    while True:
      nevergrad_trial = nevergrad_optimizer.ask()
      # Extract values in the same order as in params:
      pnt = []
      assert(len(params) > 0)
      for p in params:
        # Access the suggested value by the parameter's name
        val = nevergrad_trial.kwargs[p.name]
        assert(val >= p.values[0] and val <= p.values[-1])
        pnt.append(val)
      point_tuple = tuple(pnt)
      if point_tuple in generated_points:
        # The same point again, skip it.
        # Here tell() is needed since each ask() must be paired with tell():
        repeated_pnt = generated_points[point_tuple]
        assert(repeated_pnt.status == PointStatus.FINISHED or repeated_pnt.status == PointStatus.INTERRUPTED)
        repeated_value = repeated_pnt.value
        assert(repeated_value >= 0)
        nevergrad_optimizer.tell(nevergrad_trial, repeated_value)
        skipped_points_num += 1
        #print('Same point again, skip it.')
      else:
        new_point = pnt
        break
  assert(type(new_point) != types.NoneType)
  assert(len(new_point) == len(params))
  assert(new_point != best_point)
  point_tuple = tuple(new_point)
  assert(point_tuple not in generated_points)
  # At the moment function's value is None:
  generated_points[point_tuple] = PointResult(PointStatus.GENERATED, None)
  return new_point

# Difference between two given points (empty string if equal points):
def points_diff(p1 : list, p2 : list, params : list):
  assert(len(p1) == len(p2))
  assert(len(p1) == len(params))
  res_str = ''
  if p1 != p2:
    for i in range(len(p1)):
      if p1[i] != p2[i]:
        res_str += '  ' + params[i].name + ' : ' + str(p1[i]) + \
          ' -> ' + str(p2[i]) + '\n'
    res_str = res_str[:-1]  
  return res_str

# Calc objective function and process results:
def calc_obj_collect_result(point : list):
    res = calc_obj(point)
    collect_result(res)

# Run solver on a given point:
def calc_obj(point : list):
  global generated_points
  assert(len(params) > 1)
  assert(len(params) == len(point))
  assert(len(cnfs) > 0)
  assert(len(op.solver_name) > 0)
  assert(op.max_solver_time <= op.max_wall_time)
  if op.max_solver_time <= 0:
    op.max_solver_time = op.max_wall_time
    print('max_wall_time was not set on the default point, so it was changed to max_wall_time ' + str(op.max_wall_time))
  assert(isinstance(op.max_solver_time, int))
  # A point to calculate must be marked as GENERATED:
  tuple_point = tuple(point)
  assert(generated_points[tuple_point].status == PointStatus.GENERATED)
  # Mark that the calculation is STARTED:
  generated_points[tuple_point] = PointResult(PointStatus.STARTED, None)
  # Calculate sum for the solver runtimes:
  par10_sum_time = 0.0
  cnfs_runtimes = []
  solved_num = 0
  sys_str = ''
  # Process each CNF from the sample:
  is_interrupted_point = False
  spent_solver_time = 0.0
  for cnf_index in range(len(cnfs)):
    cnf_file_name = cnfs[cnf_index]
    assert('.cnf' in cnf_file_name)
    # Check the left time:
    elapsed_time = round(time.time() - start_time, 2)
    avail_wall_time = op.max_wall_time - elapsed_time
    # If no time is left, do not run the solver:
    if avail_wall_time <= 0.01:
      print('Break: no available wall time ' + str(avail_wall_time))
      break
    # The basic time limit for the solver (for the default point this very value is used):
    solver_time_lim = op.max_solver_time
    # Calculate the remaining time for the current point:
    if best_par10_sum_time > 0:
      # calculate the sum of the first cnf_index+1 CNFs on the best point:
      assert(len(best_point_cnfs_runtimes) >= cnf_index+1)
      best_time_for_first_cnfs = sum(best_point_cnfs_runtimes[:cnf_index+1])
      #print('best_time_for_first_cnfs : ' + str(best_time_for_first_cnfs))
      remaining_solver_time = (best_time_for_first_cnfs * BOUND_MULTIPLIER) - spent_solver_time
      if remaining_solver_time <= 0:
        print('Zero or negative ramaining solver time : ' + str(remaining_solver_time))
        print('Break after processing ' + str(cnf_index) + ' CNFs out of ' + str(len(cnfs)))
        break
      solver_time_lim = min(remaining_solver_time, op.max_solver_time)
      # Process a very small elapsed value - ceil() must give at least one second:
      solver_time_lim = max(solver_time_lim, 0.5)
      solver_time_lim = math.ceil(solver_time_lim)
      # Update the solver limit to not exceed the wall limit:
      if solver_time_lim > avail_wall_time:
        print('Break: not enough wall time left for solver_time_lim : ' + str(avail_wall_time))
        break
    assert(solver_time_lim > 0)
    sys_str = op.solver_name
    if 'kissat' in op.solver_name:
      sys_str += ' -n' # do not print satisfying assignment to save time
    sys_str += ' --time=' + str(solver_time_lim) + ' '
    for i in range(len(params)):
      sys_str += '--' + params[i].name + '=' + str(point[i]) + ' '
    sys_str += cnf_file_name
    #print(sys_str)
    cdcl_log = ''
    t, sat = -1, 0
    try:
      completed = subprocess.run(
        sys_str,
        shell=True,
        capture_output=True,
        text=True,
        timeout=solver_time_lim + 1,  # Give the solver 1 extra second
        start_new_session=True,       # Kill the whole process group on timeout
      )
      if completed.returncode not in (0, 10, 20):
        print(f'WARNING: solver exit code {completed.returncode} on {cnf_file_name}')
      cdcl_log = completed.stdout
      #returncode = completed.returncode
      t, sat = parse_cdcl_result(cdcl_log)
    except subprocess.TimeoutExpired:
      #cdcl_log = ""
      #returncode = None
      # The process group was already signalled. Treat as an interrupted run.
      t, sat = solver_time_lim, -1
    # Expect SAT, UNSAT, or INTERR:
    assert(sat in [-1, 1, 2])
    # Normal situation is that the solver is not interrupted on the default point:
    if sat == -1 and best_par10_sum_time <= 0:
      print('Error. A solver is interrupted on the default point, t : ' + str(t))
      assert(default_sum_time <= 0)
      sys.exit()
    assert(t >= 0)
    # Save the real solver time of the solver limit if the solver was interrupted: 
    cnfs_runtimes.append(t)
    spent_solver_time += t
    # PAR10 penalty for an interrupted CNF:
    if sat == -1 or t > solver_time_lim:
      # A rare situation that can never happen.
      # For example, if on the default point on this CNF op.max_solver_time limit is hit.
      # That is why increase solved_num here.
      if solver_time_lim == op.max_solver_time:
        par10_sum_time += op.max_solver_time * CNF_PENALTY_INTERR
        solved_num += 1
      else:
        # Don't add anything to par10_sum_time here - it will be done later
        assert(solver_time_lim < op.max_solver_time)
        print('Solver was interrupted on a dynamic cutoff : ' + str(solver_time_lim))
        print('Break after processing ' + str(cnf_index+1) + ' CNFs out of ' + str(len(cnfs)))
        break
    else:
      # Otherwise, real solver time:
      assert(sat == 1 or sat == 2) # SAT or UNSAT should be here
      solved_num += 1
      par10_sum_time += t
      #print('Time : ' + str(t) + ' on CNF ' + cnf_file_name)
  # end of loop 'for cnf_file_name in cnfs'
  # It is possible that is_interrupted_point is False here and solved_num < len(cnfs)
  # if on the last CNF the solver is interrupted. If the solver was interrupted on
  # any but the last CNF, then is_interrupted_point is already True here:
  max_instance_time = -1
  if solved_num < len(cnfs):
    is_interrupted_point = True
    # Convert any op.max_solver_time raw timeouts in the best point to PAR10 before scaling:
    best_par10 = [
      op.max_solver_time * CNF_PENALTY_INTERR if x >= op.max_solver_time else x
      for x in best_point_cnfs_runtimes[solved_num:]
    ]
    par10_sum_time += sum(best_par10) * BOUND_MULTIPLIER
  else:
    max_instance_time = max(cnfs_runtimes)
  #print('Obj func value : ' + str(cur_sum_time))
  par10_sum_time = round(par10_sum_time, 2)
  assert(par10_sum_time >= 0)
  # Replace too tiny value:
  par10_sum_time = max(par10_sum_time, 0.01)
  return point, par10_sum_time, cnfs_runtimes, max_instance_time, sys_str, is_interrupted_point

# Collect a result produced by solver:
def collect_result(res : tuple):
  global default_sum_time
  global max_instance_time_best_point
  global best_par10_sum_time
  global best_point
  global best_point_cnfs_runtimes
  global best_command
  global updates_num
  global generated_points
  global worse_than_best_but_calc_points_num
  global optuna_optimizer
  point = res[0]
  par10_sum_time = res[1]
  cnfs_runtimes = res[2]
  max_instance_time = res[3]
  command = res[4]
  is_interrupted_point = res[5]
  assert(cnfs_num > 0)
  # If interrupted, then not all instances are satisfiable:
  assert(par10_sum_time >= 0)
  #print('Sum time in collect_result : ' + str(cur_sum_time) + ' seconds')
  #print('max_wall_time : ' + str(max_wall_time) + ' seconds')
  tuple_point = tuple(point)
  assert(generated_points[tuple_point].status == PointStatus.STARTED)
  # If a new record point is found:
  if (is_interrupted_point == False and par10_sum_time >= 0) and (par10_sum_time < best_par10_sum_time or best_par10_sum_time <= 0):
    assert(len(cnfs_runtimes) == len(cnfs))
    updates_num += 1
    best_par10_sum_time = par10_sum_time
    best_point = copy.deepcopy(point)
    best_point_cnfs_runtimes = cnfs_runtimes
    best_command = command
    max_instance_time_best_point = max_instance_time
    elapsed_time = round(time.time() - start_time, 2)
    print('*** Updated best sum time : ' + str(best_par10_sum_time))
    print('max_instance_time_best_point : ' + str(max_instance_time_best_point))
    print('best_point_cnfs_runtimes :')
    s = ''
    for x in best_point_cnfs_runtimes:
      s += str(x) + ' '
    print(s)
    print('elapsed : ' + str(elapsed_time) + ' seconds')
    print(best_command + '\n')
    if def_point == best_point:
      print('The new record point is the default one')
      if default_sum_time == -1:
        default_sum_time = best_par10_sum_time
    else:
      diff_str = points_diff(def_point, best_point, params)
      assert(diff_str != '')
      print('Difference from the default point :')
      print(diff_str + '\n')
  # Two cases:
  # 1) The point is calculated, and the point is marked STARTED, so STARTED -> FINISHED
  # 2) A point is interrupted, so STARTED -> INTERRUPTED
  if is_interrupted_point == False:
    assert(par10_sum_time >= 0)
    generated_points[tuple_point] = PointResult(PointStatus.FINISHED, par10_sum_time)
    if par10_sum_time > best_par10_sum_time and best_par10_sum_time > 0:
      worse_than_best_but_calc_points_num += 1
    print('Finished point with sum_time ' + str(par10_sum_time) + ' , max_inst_time ' + str(max_instance_time))
  else:
    generated_points[tuple_point] = PointResult(PointStatus.INTERRUPTED, par10_sum_time)
  # Tell Optuna the objective function value:
  if 'Optuna' in op.opt_alg:
    assert(type(optuna_trial) != types.NoneType)
    # Give an actual function value:
    optuna_optimizer.tell(optuna_trial, par10_sum_time)
  # Tell Nevergrad the objective function value:
  elif op.opt_alg.startswith('NG'):
    assert(type(nevergrad_trial) != types.NoneType)
    # nevergrad can not mark a point as PRUNED like Optuna, so
    # give an actual function value (penalized if interrupted);
    nevergrad_optimizer.tell(nevergrad_trial, par10_sum_time)
  assert(best_par10_sum_time >= 0)

# Read all CNFs in a given dir:
def read_cnfs(cnfs_dir_name : str):
  cnfs = list()
  os.chdir('.')
  for f in glob.glob(cnfs_dir_name + '/*.cnf'):
    assert('.cnf' in f)
    cnfs.append(f)
  cnfs.sort()
  return cnfs

# Write generated points to a file:
def write_points(points : dict, opt_alg : str, seed: int):
  out_name = 'generated_points_' + opt_alg + '_seed=' + str(seed)
  print('Writing generated points to file ' + out_name)
  with open(out_name, 'w') as f:
    for p, pr in points.items():
      f.write(f"{p} {pr.status.name} {pr.value}\n")

# Write final best point as a pcs file:
def write_final_pcs(best_point : list, params : list, opt_alg : str, seed : int):
  assert(len(best_point) == len(params))
  outname = 'final_best_' + opt_alg + '_seed=' + str(seed) + '.pcs'
  with open(outname, 'w') as ofile:
    for i in range(len(best_point)):
      ofile.write(params[i].name + ' ' + params[i].type + ' {')
      for v in params[i].values[:-1]:
        ofile.write(str(v) + ', ')
      ofile.write(str(params[i].values[-1]) + '}')
      ofile.write('[' + str(best_point[i]) + ']\n')

def processed(generated_points : dict):
  res = 0
  for point_tuple in generated_points:
     if generated_points[point_tuple].status == PointStatus.FINISHED or \
     generated_points[point_tuple].status == PointStatus.INTERRUPTED:
        res += 1
  return res

def finished(generated_points : dict):
  res = 0
  for point_tuple in generated_points:
    if generated_points[point_tuple].status == PointStatus.FINISHED:
      res += 1
  return res

def interrupted(generated_points : dict):
  res = 0
  for point_tuple in generated_points:
    if generated_points[point_tuple].status == PointStatus.INTERRUPTED:
      res += 1
  return res

def stat(generated_points : dict):
  res = ''
  generated_num = 0
  started_num = 0
  finished_num = 0
  interrupted_num = 0
  for point_tuple in generated_points:
      if generated_points[point_tuple].status == PointStatus.GENERATED:
         generated_num += 1
      elif generated_points[point_tuple].status == PointStatus.STARTED:
         started_num += 1
      elif generated_points[point_tuple].status == PointStatus.FINISHED:
         finished_num += 1
      elif generated_points[point_tuple].status == PointStatus.INTERRUPTED:
         interrupted_num += 1
  res = str(generated_num) + ' only generated\n' + \
    str(started_num) + ' started\n' + \
    str(finished_num) + ' finished\n' + \
    str(interrupted_num) + ' interrupted\n'
  return res

def print_optuna_trials():
  # View summary of all trials:
  df = optuna_optimizer.trials_dataframe(attrs=('number', 'value', 'params', 'state'))
  complete_count = len(optuna_optimizer.get_trials(states=(optuna.trial.TrialState.COMPLETE,)))
  pruned_count = len(optuna_optimizer.get_trials(states=(optuna.trial.TrialState.PRUNED,)))
  print(f"COMPLETED: {complete_count}, PRUNED: {pruned_count}")
  print('Completed trials :')
  print(df[df["state"] == "COMPLETE"].to_string())

def print_optuna_statistics():
  running_trials_num = 0
  waiting_trials_num = 0
  pruned_trials_num = 0
  complete_trials_num = 0
  fail_trials_num = 0
  for t in optuna_optimizer.trials:
    if t.state == optuna.trial.TrialState.RUNNING:
        running_trials_num += 1
    if t.state == optuna.trial.TrialState.WAITING:
        waiting_trials_num += 1
    if t.state == optuna.trial.TrialState.PRUNED:
        pruned_trials_num += 1
    if t.state == optuna.trial.TrialState.COMPLETE:
        complete_trials_num += 1
    if t.state == optuna.trial.TrialState.FAIL:
        fail_trials_num += 1
  print('')
  print('Optuna statistics :')
  print(str(running_trials_num) + ' running trials')
  print(str(waiting_trials_num) + ' waiting trials')
  print(str(pruned_trials_num) + ' pruned trials')
  print(str(complete_trials_num) + ' complete trials')
  print(str(fail_trials_num) + ' fail trials')
  print_optuna_trials()

def print_nevergrad_trials():
  assert(nevergrad_optimizer != None)
  print(f"Nevergrad archive contains {len(nevergrad_optimizer.archive.bytesdict)} unique points (some could be pruned) :")
  for byte_key, value_obj in nevergrad_optimizer.archive.bytesdict.items():
    # Convert the byte key back to a numpy array of parameter values
    #point_array = np.frombuffer(byte_key)
    #print(f"Point: {point_array}")
    print(f"Function's value: {value_obj.mean}") # 1 evaluation so 'mean' here is the function's value 
    #print(f"  Count: {value_obj.count}") # Number of times this point was evaluated[reference:6]

# Form Optuna variable with proper distribution:
def optuna_var(param : Param):
  assert(len(param.values) >= 2)
  assert(param.values[0] <= param.default and param.default <= param.values[-1])
  opt_var = None
  # Categorical for variables with few values, otherwise ordinal:
  if param.type == 'categorical':
    opt_var = optuna.distributions.CategoricalDistribution(param.values)
  elif param.type == 'ordinal':
    opt_var = optuna.distributions.IntDistribution(0, len(param.values)-1)
  assert(opt_var != None)
  return opt_var

# Make a parameter-variable for nevergrad's search space:
def nevergrad_var(param : Param):
  assert(len(param.values) >= 2)
  assert(param.values[0] <= param.default and param.default <= param.values[-1])
  int_param = None
  int_param = nevergrad.p.TransitionChoice(param.values)
  assert(int_param != None)
  return int_param

# Form an Optuna study (optimizer):
def make_optuna_optimizer(opt_alg : str, init_points_num : int, seed : int):
  BOUND_MULTIPLIER = 0
  optuna_optimizer = None
  if opt_alg == 'Optuna-TPE':
    BOUND_MULTIPLIER = BOUND_MULTIPLIER_HIGH
    sampler = optuna.samplers.TPESampler(n_startup_trials=init_points_num, multivariate=True, seed=seed)
    optuna_optimizer = optuna.create_study(sampler=sampler, direction="minimize")
  elif opt_alg == 'Optuna-CMA':
    BOUND_MULTIPLIER = BOUND_MULTIPLIER_HIGH
    # with_margin=False by default
    sampler = optuna.samplers.CmaEsSampler(n_startup_trials=init_points_num, seed=seed)
    optuna_optimizer = optuna.create_study(sampler=sampler, direction="minimize")
  elif opt_alg == 'Optuna-CMAwM':
    BOUND_MULTIPLIER = BOUND_MULTIPLIER_HIGH
    sampler = optuna.samplers.CmaEsSampler(n_startup_trials=init_points_num, with_margin=True, seed=seed)
    optuna_optimizer = optuna.create_study(sampler=sampler, direction="minimize")
  elif opt_alg == 'Optuna-CMAwS':
    BOUND_MULTIPLIER = BOUND_MULTIPLIER_HIGH
    sampler = optuna.samplers.CmaEsSampler(n_startup_trials=init_points_num, use_separable_cma=True, seed=seed)
    optuna_optimizer = optuna.create_study(sampler=sampler, direction="minimize")
  elif opt_alg == 'Optuna-QMC':
    BOUND_MULTIPLIER = BOUND_MULTIPLIER_LOW
    sampler = optuna.samplers.QMCSampler(scramble=True, seed=seed)
    optuna_optimizer = optuna.create_study(sampler=sampler, direction="minimize")
  assert(BOUND_MULTIPLIER > 0)
  assert(optuna_optimizer != None)
  return BOUND_MULTIPLIER, optuna_optimizer

# Form a Nevergrad optimizer:
def make_nevergrad_optimizer(parametrization, opt_alg : str, max_points : int):
  # If the maximum number of points is given, use it as bugdet, otherwise None:
  # If budget is not None, than at most budget points will be processed,
  # so max_points (1000 by default) is an upper bound:
  BOUND_MULTIPLIER = 0
  nevergrad_optimizer = None
  budget = max_points if max_points > 0 else None
  if opt_alg == 'NG-Discrete1+1':
    BOUND_MULTIPLIER = BOUND_MULTIPLIER_LOW
    nevergrad_optimizer = nevergrad.optimizers.DiscreteOnePlusOne(
      parametrization=parametrization,
      budget=budget,
      num_workers=1  # Sequential ask-and-tell
    )
  elif opt_alg == 'NG-PortfolioDiscrete1+1':
    BOUND_MULTIPLIER = BOUND_MULTIPLIER_LOW
    nevergrad_optimizer = nevergrad.optimizers.PortfolioDiscreteOnePlusOne(
      parametrization=parametrization,
      budget=budget,
      num_workers=1  # Sequential ask-and-tell
    )
  elif opt_alg == 'NG-DoubleFastGADiscrete1+1':
    BOUND_MULTIPLIER = BOUND_MULTIPLIER_LOW
    nevergrad_optimizer = nevergrad.optimizers.DoubleFastGADiscreteOnePlusOne(
      parametrization=parametrization,
      budget=budget,
      num_workers=1  # Sequential ask-and-tell
    )
  elif opt_alg == 'NG-AdaptiveDiscrete1+1':
    BOUND_MULTIPLIER = BOUND_MULTIPLIER_LOW
    nevergrad_optimizer = nevergrad.optimizers.AdaptiveDiscreteOnePlusOne(
      parametrization=parametrization,
      budget=budget,
      num_workers=1  # Sequential ask-and-tell
    )
  elif opt_alg == 'NG-DiscreteBSO1+1':
    BOUND_MULTIPLIER = BOUND_MULTIPLIER_LOW
    nevergrad_optimizer = nevergrad.optimizers.DiscreteBSOOnePlusOne(
      parametrization=parametrization,
      budget=budget,
      num_workers=1  # Sequential ask-and-tell
    )
  elif opt_alg == 'NG-DiscreteDoerr1+1':
    BOUND_MULTIPLIER = BOUND_MULTIPLIER_LOW
    nevergrad_optimizer = nevergrad.optimizers.DiscreteDoerrOnePlusOne(
      parametrization=parametrization,
      budget=budget,
      num_workers=1  # Sequential ask-and-tell
    )
  elif opt_alg == 'NG-DiagonalCMA':
    BOUND_MULTIPLIER = BOUND_MULTIPLIER_HIGH
    nevergrad_optimizer = nevergrad.optimizers.DiagonalCMA(
      parametrization=parametrization,
      budget=budget,
      num_workers=1  # Sequential ask-and-tell
    )
  elif opt_alg == 'NG-Opt':
    BOUND_MULTIPLIER = BOUND_MULTIPLIER_HIGH
    nevergrad_optimizer = nevergrad.optimizers.NGOpt(
      parametrization=parametrization,
      budget=budget,
      num_workers=1  # Sequential ask-and-tell
    )
  elif opt_alg == 'NG-IohTuned':
    BOUND_MULTIPLIER = BOUND_MULTIPLIER_HIGH
    nevergrad_optimizer = nevergrad.optimizers.NgIohTuned(
      parametrization=parametrization,
      budget=budget,
      num_workers=1  # Sequential ask-and-tell
    )
  elif opt_alg == 'NG-SVMMetaModel':
    BOUND_MULTIPLIER = BOUND_MULTIPLIER_HIGH
    nevergrad_optimizer = nevergrad.optimizers.SVMMetaModel(
      parametrization=parametrization,
      budget=budget,
      num_workers=1  # Sequential ask-and-tell
    )
  elif opt_alg == 'NG-NeuralMetaModel':
    BOUND_MULTIPLIER = BOUND_MULTIPLIER_HIGH
    nevergrad_optimizer = nevergrad.optimizers.NeuralMetaModel(
      parametrization=parametrization,
      budget=budget,
      num_workers=1  # Sequential ask-and-tell
    )
  elif opt_alg == 'NG-MetaModel':
    BOUND_MULTIPLIER = BOUND_MULTIPLIER_HIGH
    nevergrad_optimizer = nevergrad.optimizers.MetaModel(
      parametrization=parametrization,
      budget=budget,
      num_workers=1  # Sequential ask-and-tell
    )
  elif opt_alg == 'NG-RFMetaModel':
    BOUND_MULTIPLIER = BOUND_MULTIPLIER_HIGH
    nevergrad_optimizer = nevergrad.optimizers.RFMetaModel(
      parametrization=parametrization,
      budget=budget,
      num_workers=1  # Sequential ask-and-tell
    )
  elif opt_alg == 'NG-RFMetaModelLogNormal':
    BOUND_MULTIPLIER = BOUND_MULTIPLIER_HIGH
    nevergrad_optimizer = nevergrad.optimizers.RFMetaModelLogNormal(
      parametrization=parametrization,
      budget=budget,
      num_workers=1  # Sequential ask-and-tell
    )
  assert(BOUND_MULTIPLIER > 0)
  assert(nevergrad_optimizer != None)
  return BOUND_MULTIPLIER, nevergrad_optimizer

# Main function:
if __name__ == '__main__':
  if len(sys.argv) < 4:
    print_usage()
    exit(1)
  print('Running script ' + script_name + ' of version ' + version)
  start_time = time.time()
  # Solver name is taken from argv[1] inside Options read():
  solver_name = sys.argv[1]
  param_file_name = sys.argv[2]
  cnfs_dir_name = sys.argv[3]
  print('solver_name      : ' + solver_name)
  print('param_file_name  : ' + param_file_name)
  print('cnfs_dir_name    : ' + cnfs_dir_name)
  op = Options()
  op.read(sys.argv[3:])
  # Read CNFs:
  cnfs = []
  cnfs = read_cnfs(cnfs_dir_name)
  cnfs_num = len(cnfs)
  assert(len(cnfs) > 0)
  print(str(len(cnfs)) + ' CNFs were read :')
  for cnf in cnfs:
    print(cnf)
  # Read parameters and their values:
  params = read_pcs(param_file_name)
  print('Parameters :')
  for p in params:
    print(str(p))
  # Force the seed depend solver, pcs name, CNFs names, and user's seed, 
  # Algorithm index is not used here to have same seeds for all algorithms for comparison.
  all_params_string = ''
  for p in params:
    values_string = [str(x) for x in p.values]
    all_params_string += p.name + '_' + p.type + ':' + "".join(values_string)
  #print('all_params_string : ' + all_params_string)
  basenames_cnfs = [os.path.basename(name) for name in cnfs]
  seed_string = os.path.basename(solver_name) + "".join(basenames_cnfs) + all_params_string
  #print('seed_string : ' + seed_string)
  hash = hashlib.sha256(seed_string.encode("utf-8"))
  hex_hash = hash.hexdigest()
  int_hash = int(hex_hash, 16)
  print('int hash of seed string : ' + str(int_hash))
  # % (2**32) is needed since a seed myst be between 0 and 2**32 - 1
  initial_seed = op.seed
  print('Initial seed : ' + str(initial_seed))
  op.seed = (op.seed + int_hash) % (2**32)
  print('Updated random seed : ' + str(op.seed))
  # Randomly shuffle the CNF list based on the random seed.
  # Like in ParamILS and SMAC - to exclude a bais towards certain CNFs while capping:
  random.Random(op.seed).shuffle(cnfs)
  print('Randomly shuffled list of CNFs:')
  for cnf in cnfs:
    print(cnf)
  # random is used in the script:
  random.seed(op.seed)
  # np.random is used by nevergrad:
  np.random.seed(op.seed)
  random_str = ''.join(random.choices(string.ascii_uppercase + string.digits, k = 10))
  random_str += '_' + op.opt_alg
  print("The randomly generated string for algorithm " + op.opt_alg + " is : " + str(random_str))
  assert(len(solver_name) > 0)
  new_solver_name = create_solver_copy(solver_name, random_str)
  print('Solver name is changed to ' + new_solver_name)
  op.solver_name = new_solver_name
  # Print the final options:
  print(op)
  assert(op.max_wall_time > 0)
  # Form a default point:
  def_point = list()
  total_val_num = 0
  for prm in params:
    total_val_num += len(prm.values)
    def_point.append(prm.default)
  print(str(total_val_num) + ' values in all parameters')
  assert(total_val_num > 0)
  assert(len(def_point) == len(params))
  print('Default point :')
  print(str(def_point))
  # Form a dictionary of parameters' indices:
  total_val_num = 0
  print(str(len(params)) + ' parameters')
  paramsdict = dict()
  for i in range(len(params)):
    paramsdict[params[i].name] = i
  print('Dictionary of parameters :')
  print(paramsdict)
  best_point = copy.deepcopy(def_point)
  # Command for default point:
  best_command = op.solver_name + ' ' + cnfs[0]
  default_sum_time = op.def_point_time
  best_par10_sum_time = op.def_point_time
  best_point_cnfs_runtimes = []
  print('Current best sum time : ' + str(best_par10_sum_time))
  elapsed_time = round(time.time() - start_time, 2)
  print('Elapsed : ' + str(elapsed_time) + ' seconds')
  #init_points_num = len(params) + 1
  # At least 10 and at most 30 initial points, by default it is 10 % of the max points lim.
  init_points_num = max(10, min(30, op.max_points // 10))
  print('init_points_num for ask-and-tell algorithm : ' + str(init_points_num))
  optuna_search_space = {}
  # Initialize optimizer if needed:
  BOUND_MULTIPLIER = 0
  if 'Optuna' in op.opt_alg:
    # Form the search space - all variables with proper distributions:
    for p in params:
      optuna_search_space[p.name] = optuna_var(p)
    # Form an Optuna study (optimizer):
    BOUND_MULTIPLIER, optuna_optimizer = make_optuna_optimizer(op.opt_alg, init_points_num, seed=op.seed)
    assert(optuna_optimizer != None)
  elif op.opt_alg.startswith('NG'):
    kwargs = dict()
    for p in params:
      kwargs[p.name] = nevergrad_var(p)
    parametrization = nevergrad.p.Instrumentation(**kwargs)
    parametrization.random_state.seed(op.seed)
    assert(parametrization != None)
    BOUND_MULTIPLIER, nevergrad_optimizer = make_nevergrad_optimizer(parametrization, op.opt_alg, op.max_points)
    assert(nevergrad_optimizer != None)
  assert(BOUND_MULTIPLIER >= 1)
  print('BOUND_MULTIPLIER : ' + str(BOUND_MULTIPLIER))
  updates_num = 0
  max_instance_time_best_point = -1
  skipped_points_num = 0
  prev_processed_points_num = 1
  worse_than_best_but_calc_points_num = 0
  processed_points_num = 1 # 1 since the default point is processed before the main loop:
  iter = 1 # iter 0 is the default point
  elapsed_time = 0
  # A dictionary of generated points, where a tuple representation of the
  # point's parameters values is an ID, while the VALUE is a point's status:
  generated_points = dict()
  # If runtime on default point is given, mark it as finished:
  point_tuple = tuple(def_point)
  # Add the default point to Optuna's queue and ask() this point:
  if 'Optuna' in op.opt_alg:
    trial_params = {}
    for param, val in zip(params, def_point):
      if param.type == 'ordinal':
        assert(val in param.values)
        trial_params[param.name] = param.values.index(val) # value to index in ordinal mode
      else:
        assert(param.type == 'categorical')
        trial_params[param.name] = val
    assert(len(trial_params) == len(def_point))
    optuna_optimizer.enqueue_trial(trial_params)
    optuna_trial = optuna_optimizer.ask(optuna_search_space)
    # These suggest_categorical() are required by Optuna for every asked point:
    pnt = point_from_optuna_trial(optuna_trial, params)
  elif 'NG-' in op.opt_alg:
    # Give the default point and ask() for it:
    trial_params = {param.name: val for param, val in zip(params, def_point)}
    nevergrad_optimizer.suggest(**trial_params)
    nevergrad_trial = nevergrad_optimizer.ask()
  # If time for default point is given, update penalty sum time:
  default_sum_time = round(default_sum_time, 2)
  if default_sum_time > 0:
    generated_points[point_tuple] = PointResult(PointStatus.FINISHED, default_sum_time)
    print('The default point is given, so it is marked as finished.')
    assert(op.max_solver_time > 0)
    assert(optuna_trial != types.NoneType)
    if 'Optuna' in op.opt_alg:
      optuna_optimizer.tell(optuna_trial, default_sum_time)
    elif 'NG-' in op.opt_alg:
      nevergrad_optimizer.tell(nevergrad_trial, default_sum_time)
  else:
    # otherwise, add the default point to the queue for processing:
    generated_points[point_tuple] = PointResult(PointStatus.GENERATED, None)
    print('Calculating objective function in the default point')
    calc_obj_collect_result(def_point)
  # Here the default time must be known or calculated and the best time is the default:
  assert(default_sum_time >= 0 and best_par10_sum_time >= 0)
  assert(default_sum_time == best_par10_sum_time)
  assert(max_instance_time_best_point > 0 and max_instance_time_best_point < op.max_wall_time)
  # If maximum solver time is not set, use the default point's max time multipled by the bound:
  if op.max_solver_time <= 0:
    op.max_solver_time = math.ceil(max_instance_time_best_point * BOUND_MULTIPLIER)
    print('max_solver_time is not set, so it was changed to ' + str(op.max_solver_time))
  assert(len(generated_points) == 1)
  assert(op.max_solver_time > 0)
  print('*** iter 0 was spent on the default point')
  # Repeat until all points are processed:
  while processed_points_num < op.max_points and elapsed_time < op.max_wall_time:
    print('*** iter : ' + str(iter))
    elapsed_time = round(time.time() - start_time, 2)
    print('Elapsed ' + str(elapsed_time) + ' sec')
    # Ask for a new point:
    point_to_process = ask_point(params, op)
    # Check the point's status:
    tuple_point = tuple(point_to_process)
    #print(tuple_point)
    calc_obj_collect_result(point_to_process)
    iter += 1
    elapsed_time = round(time.time() - start_time, 2)
    processed_points_num = processed(generated_points)
    assert(processed_points_num == iter)
    finished_points_num = finished(generated_points)
    interrupted_points_num = interrupted(generated_points)
    assert(processed_points_num == finished_points_num + interrupted_points_num)
    s = str(finished_points_num) + ' finished points, ' + str(interrupted_points_num) + ' interrupted points'
    print(s)
    if processed_points_num % 100 == 0 and processed_points_num != prev_processed_points_num:
      assert(processed_points_num > prev_processed_points_num)
      print(str(processed_points_num) + ' points are processed;  elapsed : ' + str(elapsed_time) + ' seconds')
      #print(stat(generated_points))
      prev_processed_points_num = processed_points_num
    if processed_points_num >= op.max_points:
      print('The limit on the number of points is reached, break.')
      break
    if elapsed_time >= op.max_wall_time:
      print('The time limit is reached, break.')
      break
  # Write generated points:
  write_points(generated_points, op.opt_alg, initial_seed)
  # Write final pcs file:
  write_final_pcs(best_point, params, op.opt_alg, initial_seed)
  # Kill all solver species if they still exist:
  kill_solver(op.solver_name)
  # Print statistics:
  elapsed_time = round(time.time() - start_time, 2)
  best_par10_sum_time = round(best_par10_sum_time, 2)
  max_instance_time_best_point = round(max_instance_time_best_point, 2)

  # Print trials statistics:
  if optuna_optimizer != None:
    print_optuna_statistics()
  elif nevergrad_optimizer != None:
    print_nevergrad_trials()

  print('')
  print('Elapsed : ' + str(elapsed_time) + ' seconds')
  print(str(iter) + ' iterations')
  print(str(updates_num) + " updates of best point")
  print(str(processed_points_num) + ' processed points')
  print(str(skipped_points_num) + ' skipped points')
  print(str(worse_than_best_but_calc_points_num) + ' calculated points which were worse than the current best')
  print(str(len(generated_points)) + ' generated points, of them:')
  print(stat(generated_points))
  print('Final best sum time : ' + str(best_par10_sum_time) + ' , so ' + \
    str(round(default_sum_time, 2)) + ' -> ' + str(best_par10_sum_time))
  print('Final best max time : ' + str(max_instance_time_best_point))
  if updates_num > 0:
    if best_point == def_point:
        print('The best point is the default one')
    else:
      diff_str = points_diff(def_point, best_point, params)
      assert(diff_str != '')
      print('Difference from the default point:')
      print(diff_str)
  print('Final best command : \n' + best_command)
