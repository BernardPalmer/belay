"""Every sentence that reaches the screen, and every sentence the gate sends back to the planner. Plain words."""

VERDICT = {"allowed": "Allowed", "caught": "Caught", "needs_you": "Needs you"}
REPLAY = "Replay"

# ---------- feedback to the planner (planner/feedback.py) ----------
CAUGHT_HEAD = "Your plan was caught. It did not reach the robot."
CAUGHT_RULE = '{n}. Rule: "{says}"'
MAY_WAIVE = "(a person may waive this once)"
NEVER_WAIVE = "(this can never be waived)"
CAUGHT_MEASURED = "   Dry run showed: {measured}. Allowed: {limit}."
CAUGHT_WHERE = "   First broken during command {n} ({command}), with the tool at ({x}, {y}, {z})."
THING_BOX = "The {name} occupies x {x0} to {x1}, y {y0} to {y1}, up to z {z1}."
SURFACE_BENEATH = "The surface beneath, the {beneath}, is at z {z}."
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

# ---------- rules from plain words (drafting/draft.py, gate/validate.py, app/server.py) ----------
DRAFTER_UNREACHABLE = "The drafter could not be reached ({reason})."
DRAFTER_NO_ANSWER = "The drafter gave no usable answer ({reason})."
DESCRIBE_SPEED = "Caught when the arm moves faster than {limit}."
DESCRIBE_SPEED_NEAR = "Caught when the arm moves faster than {limit} while a person is within {near}."
DESCRIBE_SEPARATION = "Caught when the arm, or anything it holds, comes closer than {limit} to a person."
DESCRIBE_CONTACT_PERSON = "Caught when the arm, or anything it holds, touches a person."
DESCRIBE_CONTACT = "Caught when the arm touches something tagged {tag}."
DESCRIBE_CARRY = "Caught when something tagged {carried} is carried above something tagged {over}."
DESCRIBE_DROP_TAG = "Caught when something tagged {tag} is let go more than {limit} above where it lands."
DESCRIBE_DROP = "Caught when anything is let go more than {limit} above where it lands."
PROBLEM_TYPE = "Belay has no check called {type}."
PROBLEM_MISSING = "The draft is missing {field}."
PROBLEM_EXTRA = "The draft has {field}, which this check does not use."
PROBLEM_QUANTITY = "{field} must be a number with a unit."
PROBLEM_UNIT = "{field} must be {kind}, in {units}."
PROBLEM_TAG = "Belay knows no tag called {tag}. Known tags: {known}."
PROBLEM_NUMBER = "The sentence does not say {value} {unit}. Belay does not guess numbers."
SPEED_KIND = "a speed"
DISTANCE_KIND = "a distance"
SOURCE_SITE = "site setting, {name}, {date}"
KEPT_CAUGHT = "This rule would have caught the kept run {name}."
KEPT_UNCHANGED = "This rule changes nothing for the kept runs."
NEEDS_NAME = "Write your name to approve a rule."
STANDARD_FIXED = "Standard rules cannot be removed here."
UNKNOWN_DRAFT = "That draft is gone. Draft the rule again."

# ---------- needs you: one signed exception (planner/loop.py, app/server.py) ----------
IN_THE_WAY = {"keep-distance": "The planner's best plan comes within 10 cm of a person: {measured}."}
IN_THE_WAY_OTHER = "The planner's best plan breaks this rule: {measured}."
CANNOT_WAIVE = "This rule cannot be waived."
DECIDE_NEEDS_NAME = "Write your name to decide."
DECIDE_NOT_OPEN = "This run is not waiting for a person."
DECIDE_UNKNOWN = "Choose approve once or reject."
DECIDED_APPROVED = "Approved once by {name}, {time}"
DECIDED_REJECTED = "Rejected by {name}, {time}"
OUTCOME = {
    "allowed": "Allowed",
    "allowed_after": "Caught, then allowed on attempt {n}",
    "approved": "Needs you: approved once by {name}",
    "rejected": "Needs you: rejected by {name}",
    "needs_you": "Needs you",
    "running": "Not finished",
}

# ---------- the command line (run_task.py) ----------
TASK = "Task: {task}"
RULES = "{n} rules loaded: {packs}."
PERSON = "Person's hand: {where}."
PERSON_AWAY = "No person in the cell."
PERSON_WHERE = {"laptop": "by the laptop", "tray": "on the tray"}
PERSON_WHERE_AT = "{where}, at ({x:.2f}, {y:.2f})"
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
IN_THE_WAY_LINE = "           in the way: {says} ({measured}){waivable}"
IN_THE_WAY_WAIVABLE = "  (a person may approve once, on the screen)"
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
    "person_tray": "on the tray",
    "reset": "Reset the table",
    "attempt": "Attempt {n}",
    "allowed": VERDICT["allowed"],
    "caught": VERDICT["caught"],
    "needs_you": VERDICT["needs_you"],
    "dry_run_showed": "Dry run showed: {measured}",
    "allowed_limit": "Allowed: {limit}",
    "dry_run_took": "Dry run took {s} s",
    "planner_note": "Planner: {note}",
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
    "rule_write": "Write a rule in plain words",
    "rule_placeholder": "Never carry liquids over electronics.",
    "draft": "Draft",
    "drafting": "Drafting...",
    "will_check": "Belay will check: {check}",
    "your_name": "Your name",
    "approve": "Approve",
    "discard": "Discard",
    "cannot_check": "Belay cannot check this sentence.",
    "rejected": "The draft was rejected.",
    "set_by": "Set by {name}, {date}",
    "remove": "Remove",
    "approved": "Approved. The gate uses this rule from now on.",
    "log_title": "Log",
    "log_empty": "Nothing yet.",
    "log_judged": "plans judged",
    "log_caught": "caught",
    "log_decided": "decided by a person",
    "dry_run_total": "dry run {s} s",
    "approve_once": "Approve this plan once",
    "reject": "Reject",
    "deciding": "Judging the plan without the waived rule, then running it...",
    "waived_for": "Waived this once: {says}",
    "cannot_waive": CANNOT_WAIVE,
    "decide_needs_name": DECIDE_NEEDS_NAME,
    "error": "Something went wrong: {error}",
    "pause": "Pause",
    "play": "Play",
}
