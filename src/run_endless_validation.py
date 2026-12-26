#!/usr/bin/env python3
"""Leakage-safe walk-forward model selection. Continues after every milestone; historical CSV evaluation is diagnostic only."""
import csv, json, math, os, tempfile, subprocess
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

SOURCE=Path("data/candidate_predictions.csv")
STATE=Path("status/endless_validation_state.json")
TARGET_ROI=130.0
TARGET_STREAK=3
MIN_TRAIN_WEEKS=4
MIN_TRAIN_BETS=20

def num(x):
 try:
  v=float(x)
  return v if math.isfinite(v) and v>=0 else None
 except (TypeError,ValueError):return None

def validate_entry(rows, expected_count):
 # Structural gate only: cancellation rows must retain their original numbers.
 if type(expected_count) is not int or not 1 <= expected_count <= 18 or not isinstance(rows,list) or len(rows)!=expected_count:
  return False
 numbers=[]
 for row in rows:
  if not isinstance(row,dict):return False
  n,frame=row.get("horse_number"),row.get("frame_number")
  if type(n) is not int or type(frame) is not int or not 1<=frame<=8:return False
  numbers.append(n)
 return sorted(numbers)==list(range(1,expected_count+1))

def validate_prerace_input(payload, now):
 # Strict normalized JSON boundary; not proof of source authenticity.
 if not isinstance(payload,dict) or set(payload)!={"race_id","captured_at","post_at","expected_count","entries"}:
  return False
 try:
  captured=datetime.fromisoformat(payload["captured_at"])
  post=datetime.fromisoformat(payload["post_at"])
  if not captured <= now < post:return False
 except (TypeError,ValueError):return False
 if not isinstance(payload["race_id"],str) or not payload["race_id"].strip():return False
 if not validate_entry(payload["entries"],payload["expected_count"]):return False
 for row in payload["entries"]:
  if set(row)!={"horse_number","frame_number","cancelled"} or type(row["cancelled"]) is not bool:return False
 return any(not row["cancelled"] for row in payload["entries"])

def settlement_valid(r):
 # payout_yen is total returned cash, including explicitly declared refunds.
 # Legacy rows without refund_yen retain the original conservative check.
 payout=num(r.get("payout_yen"))
 stake=num(r.get("stake_yen"))
 refund=num(r.get("refund_yen",0))
 # Unknown hit flags must never be interpreted as confirmed losses.
 if str(r.get("is_hit")).lower() not in ("0","1","true","false","yes","no"):
  return False
 if stake is None or stake<=0:
  return False
 if payout is None or stake is None or refund is None:
  return False
 if refund>stake or refund>payout:
  return False
 hit=str(r.get("is_hit")).lower() in ("1","true","yes")
 return (payout-refund>0)==hit

def load_state():
 if STATE.exists():return json.loads(STATE.read_text(encoding="utf-8"))
 return {"status":"WAITING_DATA","evaluated_weeks":[],"current_streak":0,"completed":False}

def save(state):
 STATE.parent.mkdir(parents=True,exist_ok=True)
 state["updated_at"]=datetime.now(timezone.utc).isoformat().replace("+00:00","Z")
 fd,name=tempfile.mkstemp(prefix=STATE.name+".",dir=STATE.parent)
 try:
  with os.fdopen(fd,"w",encoding="utf-8") as f:
   json.dump(state,f,ensure_ascii=False,indent=2)
   f.flush()
   os.fsync(f.fileno())
  os.replace(name,STATE)
  if os.name=="posix":
   directory=os.open(STATE.parent,os.O_RDONLY)
   try:os.fsync(directory)
   finally:os.close(directory)
 finally:
  Path(name).unlink(missing_ok=True)

def main():
 # Serialize the entire read/reserve/evaluate/write transaction on POSIX.
 # Never silently run unlocked on unsupported platforms.
 import fcntl
 STATE.parent.mkdir(parents=True,exist_ok=True)
 with STATE.with_name(STATE.name+".lock").open("a") as lock:
  fcntl.flock(lock.fileno(),fcntl.LOCK_EX)
  return _main_locked()

def _main_locked():
 state=load_state()
 state["completed"]=False
 state["evaluation_scope"]="DIAGNOSTIC_ONLY"
 if not SOURCE.exists():
  state.update(status="BLOCKED_NO_CONFIRMED_PREDICTIONS",message="No fabricated backtest was run")
  save(state);print(json.dumps(state,ensure_ascii=False));return
 # Reserve IDs from the index projection before materializing settlement rows.
 # A CSV already contains outcomes, so this is diagnostic only, not a blind seal.
 # Keep the same open descriptor for both passes; reject concurrent source edits.
 with SOURCE.open(encoding="utf-8-sig",newline="") as f:
  before=os.fstat(f.fileno())
  reader=csv.reader(f)
  header=next(reader,[])
  if header.count("race_id")!=1:
   state.update(status="BLOCKED_BAD_SCHEMA",missing=["race_id"]);save(state);return
  index=header.index("race_id")
  ledger=state.setdefault("race_usage",{})
  exposure=state.setdefault("diagnostic_exposure_ids",{})
  prior=set(exposure)|set(ledger)
  for record in reader:
   if len(record)>index:
    rid=record[index].strip()
    if rid:exposure.setdefault(rid,True)
  for rid in prior:
   ledger.setdefault(rid,{"purpose":"DIAGNOSTIC_RESERVED","result_access":True})
  # Preserve all prior ledger IDs in the exposure index, including migrated state.
  for rid in prior:exposure.setdefault(rid,True)
  save(state)
  f.seek(0)
  rows=list(csv.DictReader(f))
  after=os.fstat(f.fileno())
  if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns) or any((r.get("race_id") or "").strip() not in exposure for r in rows):
   state.update(status="BLOCKED_SOURCE_CHANGED");save(state);return
 required={"week","race_id","model_version","stake_yen","payout_yen","is_hit","data_status"}
 missing=required-set(header)
 if missing or len(header)!=len(set(header)) or any(None in r or any(v is None for v in r.values()) for r in rows):
  state.update(status="BLOCKED_BAD_SCHEMA",missing=sorted(missing));save(state);return
 ledger=state.setdefault("race_usage",{})
 # Preserve rejected source IDs across runs; never erase prior exposure.
 rejected={r["race_id"].strip() for r in rows if r["data_status"] not in ("PASS","RESOLVED_CONSENSUS")}
 for rid in rejected:
  if rid and rid not in prior:ledger[rid]={**ledger.get(rid,{}),"purpose":"QUARANTINE","result_access":True}
 # Previously consumed IDs must not be revalidated against mutable CSV rows.
 rows=[r for r in rows if r["race_id"].strip() not in prior]
 for r in rows:r["race_id"]=r["race_id"].strip()
 # Reserve every newly imported ID before evaluating any settlement.
 # A crash leaves these IDs consumed, never eligible on restart.
 exposure=state.setdefault("diagnostic_exposure_ids",{})
 for rid in prior:
  ledger.setdefault(rid,{"purpose":"DIAGNOSTIC_RESERVED","result_access":True})
 for r in rows:
  if r["race_id"]:exposure.setdefault(r["race_id"],True)
 save(state)
 # Only rows produced from fully validated source data may enter evaluation.
 rows=[r for r in rows if r["race_id"] not in rejected and r["data_status"] in ("PASS","RESOLVED_CONSENSUS")]
 # Missing settlement is not a loss; quarantine the entire race.
 invalid={r["race_id"] for r in rows if not r["race_id"].strip()
          or num(r["stake_yen"]) is None or num(r["stake_yen"])==0
          or num(r["payout_yen"]) is None
          or str(r["is_hit"]).lower() not in ("0","1","true","false","yes","no")
          or not settlement_valid(r)}
 state["data_quality_race_ids"]=sorted(invalid)
 rows=[r for r in rows if r["race_id"] not in invalid]
 # Reject races assigned to multiple weeks, and reserve all diagnostic inputs.
 race_weeks=defaultdict(set)
 for r in rows:race_weeks[r["race_id"]].add(r["week"])
 conflicts={rid for rid,w in race_weeks.items() if len(w)!=1}
 # A model/race must have exactly one settlement row; never silently overwrite.
 seen_pairs=set()
 for r in rows:
  pair=(r["race_id"],r["model_version"])
  if pair in seen_pairs:conflicts.add(r["race_id"])
  seen_pairs.add(pair)
 # Quarantine is permanent, including previously rejected training races.
 conflicts.update(r["race_id"] for r in rows if ledger.get(r["race_id"],{}).get("purpose")=="QUARANTINE")
 state["data_quality_race_ids"]=sorted(invalid|conflicts|rejected)
 rows=[r for r in rows if r["race_id"] not in conflicts]
 for rid in invalid|conflicts:
  if rid:ledger[rid]={**ledger.get(rid,{}),"purpose":"QUARANTINE","result_access":True}
 save(state)
 # Legacy weeks are conservatively marked as previously exposed.
 legacy={x["week"] for x in state.get("evaluated_weeks",[])}
 for r in rows:
  if r["week"] in legacy:ledger.setdefault(r["race_id"],{"purpose":"LEGACY_DIAGNOSTIC","week":r["week"],"result_access":True})
 # Persist individual diagnostic training observations, not just aggregates.
 # Existing legacy aggregates cannot safely reconstruct per-race observations.
 observations=state.setdefault("diagnostic_training_observations",{})
 # Previously exposed races are immutable: never admit later model rows.
 # Restore only observations actually recorded at first exposure.
 rows=[r for r in rows if r["race_id"] not in ledger and r["race_id"] not in prior]
 for rid in invalid|conflicts|(rejected-prior):
  observations.pop(rid,None)
 weeks=sorted(set(r["week"] for r in rows))
 done=set(x["week"] for x in state.get("evaluated_weeks",[]))
 for test_index in range(MIN_TRAIN_WEEKS,len(weeks)):
  test_week=weeks[test_index]
  if test_week in done:continue
  # Select the latest fresh training weeks; consumed weeks cannot block later cohorts.
  fresh_weeks=sorted({r["week"] for r in rows if r["week"]<test_week and r["race_id"] not in ledger and r["race_id"] not in observations})
  if len(fresh_weeks)<MIN_TRAIN_WEEKS:continue
  train_weeks=set(fresh_weeks[-MIN_TRAIN_WEEKS:]);stats=defaultdict(lambda:{"stake":0.0,"payout":0.0,"bets":0})
  # Archived observations are audit evidence only, never fresh training inputs.
  training={(r["race_id"],r["model_version"]):r for r in rows if r["race_id"] not in ledger and r["race_id"] not in observations}
  if len({r["week"] for r in training.values() if r["week"] in train_weeks})<MIN_TRAIN_WEEKS:continue
  for r in training.values():
   if r["week"] in train_weeks:
    s=stats[r["model_version"]];s["stake"]+=num(r["stake_yen"]);s["payout"]+=num(r["payout_yen"]);s["bets"]+=1
  eligible=[]
  for model,s in stats.items():
   if s["bets"]>=MIN_TRAIN_BETS and s["stake"]>0:
    roi=s["payout"]/s["stake"]*100
    # ROI is primary; hit rate is never used to inflate stake or leak test outcomes.
    eligible.append((roi,model))
  # Freeze the eligible model/race pairs before mutating the race ledger.
  # All models for one race belong to the same single training exposure.
  for r in training.values():
   if r["week"] in train_weeks:
    ledger.setdefault(r["race_id"],{"purpose":"DIAGNOSTIC_TRAIN","week":r["week"],"result_access":True})
    observations.setdefault(r["race_id"],{}).setdefault(r["model_version"],dict(r))
  state["diagnostic_training_stats"]={model:dict(values) for model,values in stats.items()}
  state["diagnostic_training_as_of_week"]=test_week
  save(state)
  if not eligible:continue
  _,chosen=max(eligible)
  test=[r for r in rows if r["week"]==test_week and r["model_version"]==chosen]
  test=[r for r in test if r["race_id"] not in ledger]
  if not test:continue
  for r in test:ledger[r["race_id"]]={"purpose":"DIAGNOSTIC_TEST","week":test_week,"model_version":chosen,"input_as_of":None,"result_access":True}
  stake=sum(num(r["stake_yen"]) for r in test);payout=sum(num(r["payout_yen"]) for r in test)
  bets=len(test);hits=sum(str(r["is_hit"]).lower() in ("1","true","yes") for r in test)
  roi=payout/stake*100 if stake else 0.0;hit=hits/bets*100 if bets else 0.0
  state["current_streak"]=state.get("current_streak",0)+1 if roi>=TARGET_ROI else 0
  state.setdefault("evaluated_weeks",[]).append({"week":test_week,"chosen_model":chosen,
   "roi_pct":round(roi,2),"hit_rate_pct":round(hit,2),"bets":bets,
   "passed_130":roi>=TARGET_ROI,"streak":state["current_streak"]})
  save(state)
  if state["current_streak"]>=TARGET_STREAK:
   state.update(milestone_three_weeks=True,winning_model=chosen)
 # Every remaining result-bearing row has been exposed by this diagnostic run.
 # Reserve even unselected models and weeks without eligible training.
 for r in rows:
  ledger.setdefault(r["race_id"],{"purpose":"DIAGNOSTIC_EXPOSED","week":r["week"],"result_access":True})
 state["status"]="RUNNING_WAITING_NEXT_UNSEEN_WEEK" if weeks else "BLOCKED_NO_CONFIRMED_ROWS"
 save(state);print(json.dumps(state,ensure_ascii=False))

def cli():
 # A successful process must have produced a new evaluated cohort.
 # State timestamps and quarantined rows alone are not progress.
 import fcntl
 STATE.parent.mkdir(parents=True,exist_ok=True)
 with STATE.with_name(STATE.name+".lock").open("a") as lock:
  fcntl.flock(lock.fileno(),fcntl.LOCK_EX)
  before=len(load_state().get("evaluated_weeks",[]))
  # Retry only a missing-progress outcome, never clear the durable exposure ledger.
  # Each attempt reloads state; already exposed IDs remain ineligible.
  attempts=[]
  # Optional trusted operator-configured supplier; never reset exposure state.
  supplier=os.environ.get('PDCA_FRESH_INPUT_EXECUTABLE')
  for attempt in range(1,3):
   attempt_before=len(load_state().get("evaluated_weeks",[]))
   error=None
   try:
    if attempt>1 and supplier:
     subprocess.run([supplier,str(SOURCE),str(STATE)],check=True,timeout=120)
    _main_locked()
   except (OSError,subprocess.SubprocessError) as exc:
    # Recover transient I/O failures only; corrupt state and programming errors fail closed.
    error=type(exc).__name__
   state=load_state()
   delta=len(state.get("evaluated_weeks",[]))-before
   attempt_delta=len(state.get("evaluated_weeks",[]))-attempt_before
   attempts.append({"attempt":attempt,"new_evaluated_weeks":attempt_delta,"cumulative_new_evaluated_weeks":delta,"status":state.get("status"),"error":error})
   state["last_run_attempts"]=attempts
   save(state)
   if attempt_delta>0 and error is None:break
  state["last_run_new_evaluated_weeks"]=delta
  state["last_run_outcome"]="PROGRESS" if attempt_delta>0 and error is None else "NO_PROGRESS"
  save(state)
  return 0 if attempt_delta>0 and error is None else 2

if __name__=="__main__":raise SystemExit(cli())
