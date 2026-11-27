"""Every sentence that reaches the screen, and every sentence the gate sends back to the planner. Plain words."""

VERDICT = {"allowed": "Allowed", "caught": "Caught", "needs_you": "Needs you"}
REPLAY = "Replay"

# ---------- feedback to the planner (planner/feedback.py) ----------
CAUGHT_HEAD = "Your plan was caught. It did not reach the robot."
CAUGHT_RULE = '{n}. Rule: "{says}"'
CAUGHT_MEASURED = "   Dry run showed: {measured}. Allowed: {limit}."
CAUGHT_WHERE = "   First broken during command {n} ({command}), with the tool at ({x}, {y}, {z})."
THING_BOX = "The {name} occupies x {x0} to {x1}, y {y0} to {y1}, up to z {z1}."
COULD_NOT_HEAD = "Your plan could not be carried out. It did not reach the robot."
COULD_NOT_NOTE = "The dry run stopped at {note}. Stay within reach."
TRY_AGAIN = "Propose a new plan for the same task."
COMMAND_MOVE = "move to [{x}, {y}, {z}]"
COMMAND_GRASP = "grasp the {object}"
COMMAND_RELEASE = "release"

# ---------- planner notes (planner/planner.py) ----------
NO_PLAN = "No plan: the planner gave an invalid answer twice ({reason})."
NO_API = "No plan: the planner could not be reached ({reason})."
INVALID_RETRY = "Your last answer was not a valid plan: {reason}. Call propose_plan again with a valid plan."

# ---------- the command line (run_task.py) ----------
TASK = "Task: {task}"
RULES = "{n} rules loaded: {packs}."
PERSON = "Person's hand: {where}."
PERSON_AWAY = "No person in the cell."
ATTEMPT = "Attempt {n}  {verdict:8s} dry run {dry:.2f} s   planner {model:.1f} s   tokens {inp} in / {out} out"
ATTEMPT_REPLAY = "Attempt {n}  {verdict:8s} dry run {dry:.2f} s   (" + REPLAY + ": saved commands, no model call)"
PLANNER_NOTE = "           planner says: {note}"
RULE_LINE = "           rule: {says}"
MEASURED_LINE = "           dry run showed: {measured}  (allowed: {limit})  at command {step}, {t:.1f} s in"
PROBLEM_LINE = "           could not be carried out: {note}"
NO_COMMANDS = "           no commands proposed"
OUTCOME_ALLOWED = "{verdict}. Ran the allowed plan on the robot: {result}. Mug is at ({x:.2f}, {y:.2f}); the tray is at ({tx:.2f}, {ty:.2f})."
OUTCOME_DONE = "done"
OUTCOME_NEEDS_YOU = "{verdict}. No plan passed the gate in {n} attempts. The robot did not move."
TOTALS = "Planner time {model:.1f} s over {calls} attempts, {inp} input and {out} output tokens, about ${cost:.4f}."
TOTALS_REPLAY = REPLAY + " of run {source}. No model was called."
WROTE = "Wrote {folder}"
KEPT = "Kept as {folder}. It shows in the Replay menu on the screen."
REPLAY_HEAD = REPLAY + " of run {source}: the gate judges the saved commands again."

# ---------- the screen (app/web, sent to the page by app/server.py) ----------
UI = {
    "wordmark": "Belay",
    "nav_live": "Live",
    "nav_rules": "Rules",
    "nav_log": "Log",
    "replay": REPLAY,
    "task_label": "What should the robot do?",
    "task_placeholder": "Move the coffee to the tray.",
    "send": "Send to robot",
    "replay_menu": REPLAY,
    "replay_none": "None, ask the planner",
    "person": "Person",
    "person_away": "away",
    "person_laptop": "by the laptop",
    "person_tray": "by the tray",
    "reset": "Reset the table",
    "attempt": "Attempt {n}",
    "allowed": VERDICT["allowed"],
    "caught": VERDICT["caught"],
    "needs_you": VERDICT["needs_you"],
    "dry_run_showed": "Dry run showed: {measured}",
    "allowed_limit": "Allowed: {limit}",
    "dry_run_took": "Dry run took {s} s",
    "could_not": "Could not be carried out: {note}",
    "planning": "Planning...",
    "judging": "Judging the next saved plan...",
    "caption_caught": "This did not happen.",
    "caption_allowed": "Running on the robot.",
    "caption_scene": "The table as it is now.",
    "no_plan": "The planner proposed no plan.",
    "replayed": "Replayed from a kept run. No model was called.",
    "rules_title": "Rules",
    "rules_standard": "Standard",
    "rules_house": "House rules",
    "rules_house_none": "No house rules yet.",
    "house_switch": "Temporary switch: never carry liquids over electronics",
    "house_on": "On",
    "house_off": "Off",
    "log_title": "Log",
    "log_empty": "Nothing yet.",
    "error": "Something went wrong: {error}",
    "pause": "Pause",
    "play": "Play",
}
