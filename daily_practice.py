"""Original placement drills. Each item has a topic, stem, answer, three distractors and a rationale."""

import hashlib
import time

import company_practice as cp

MODE = "Daily aptitude (no AI)"
SKILLS = (cp.MATH, cp.ENGLISH, cp.VERBAL, cp.LOGIC)
REMAINING = "Finish today's remaining skills"

ENGLISH_ITEMS = (
    (
        "Agreement",
        "Each of the candidates ___ a separate login.",
        "has",
        "have",
        "are having",
        "were having",
        "The subject 'each' takes a singular verb.",
    ),
    (
        "Tenses",
        "By the time the client called yesterday, we ___ the patch.",
        "had deployed",
        "will deploy",
        "deploy",
        "have deployed",
        "Use the past perfect for an action completed before another event in the past.",
    ),
    (
        "Prepositions",
        "The analyst is responsible ___ checking the totals.",
        "for",
        "at",
        "of",
        "from",
        "The standard construction is 'responsible for' a task.",
    ),
    (
        "Editing",
        "Choose the most concise sentence without changing the meaning of 'The meeting was postponed until Friday.'",
        "The meeting was moved to Friday.",
        "The meeting was cancelled.",
        "The meeting was held on Friday.",
        "The meeting may be on Friday.",
        "Only 'moved to Friday' keeps the confirmed change of date.",
    ),
    (
        "Articles",
        "Ravi submitted ___ honest account of the outage.",
        "an",
        "a",
        "many",
        "some of",
        "The h in 'honest' is silent, so the first sound is a vowel.",
    ),
    (
        "Vocabulary",
        "The manager asked for a concise update. What kind of update did she request?",
        "Brief and clear",
        "Highly technical",
        "Written by several people",
        "Strictly confidential",
        "Concise writing conveys the important points in few words.",
    ),
    (
        "Voice",
        "Choose the passive equivalent of 'The committee approved the proposal.'",
        "The proposal was approved by the committee.",
        "The committee was approved by the proposal.",
        "The proposal is approving the committee.",
        "The proposal will be approved by the committee.",
        "The object becomes the subject, and the simple past becomes 'was approved'.",
    ),
    (
        "Modifiers",
        "Which sentence makes it clear that Leena read the report?",
        "After reading the report, Leena revised the plan.",
        "After reading the report, the plan was revised.",
        "The plan read the report and was revised.",
        "The report revised Leena's plan.",
        "Leena immediately follows the introductory phrase, so she is the reader.",
    ),
    (
        "Conditionals",
        "If I had known about the delay, I ___ you earlier.",
        "would have called",
        "will call",
        "would call tomorrow",
        "am calling",
        "An unreal past condition takes 'would have' followed by a past participle.",
    ),
    (
        "Word choice",
        "The new timetable will ___ our commute. Choose the verb meaning 'influence'.",
        "affect",
        "effect",
        "affects",
        "affected",
        "The modal 'will' requires the base form. 'Affect' means influence, while 'effect' as a verb means bring about.",
    ),
    (
        "Parallelism",
        "The role involves testing applications, documenting issues and ___ reports.",
        "writing",
        "to write",
        "wrote",
        "writes",
        "The coordinated activities should all use the -ing form.",
    ),
    (
        "Punctuation",
        "One manager owns several files. Choose the correct possessive phrase.",
        "the manager's files",
        "the managers' files",
        "the managers files",
        "the manager files'",
        "A singular possessor takes apostrophe plus s.",
    ),
    (
        "Reported speech",
        "On Monday, Priya said, 'I will call tomorrow.' Which sentence reports this on Friday with normal tense backshift?",
        "Priya said she would call on Tuesday.",
        "Priya said she would call on Saturday.",
        "Priya said I would call on Tuesday.",
        "Priya said she called on Sunday.",
        "Monday's 'tomorrow' is Tuesday. 'I' becomes 'she' and 'will' becomes 'would'.",
    ),
    (
        "Connectors",
        "The first prototype failed. ___, the team used the results to improve the design. Choose a connector showing contrast.",
        "Nevertheless",
        "For example",
        "Similarly",
        "In addition",
        "Nevertheless signals an unexpected positive response to the failure.",
    ),
    (
        "Spelling",
        "Choose the correctly spelt word for a place to stay.",
        "accommodation",
        "accomodation",
        "acommodation",
        "acomodation",
        "Accommodation has both a double c and a double m.",
    ),
)

VERBAL_ITEMS = (
    (
        "Inference",
        "All priority requests require approval. Request P is a priority request. What follows?",
        "P requires approval.",
        "P has already been approved.",
        "P is the only priority request.",
        "Every approved request is a priority request.",
        "Apply the rule to P. Requiring approval does not tell us whether it has been granted.",
    ),
    (
        "Analogy",
        "Blueprint is to building as recipe is to ___.",
        "dish",
        "kitchen",
        "ingredient",
        "chef",
        "The first item gives instructions or a plan for producing the second.",
    ),
    (
        "Assumptions",
        "A firm moves its stand-up meeting online to cut travel time. Which assumption connects the action to its goal?",
        "Some travel is required solely to attend the meeting.",
        "Online meetings are always shorter.",
        "Every employee owns a car.",
        "The entire workforce lives nearby.",
        "Travel time can fall if attending online removes a trip that would otherwise be necessary.",
    ),
    (
        "Strengthening",
        "A team claims a new checklist reduced packing errors. Which finding supports the claim most directly?",
        "With similar orders, teams using the checklist made fewer errors than teams without it.",
        "The checklist was printed in colour.",
        "The warehouse hired a new designer.",
        "Most customers ordered on Fridays.",
        "Comparable orders and a group without the checklist give a direct comparison.",
    ),
    (
        "Weakening",
        "A store credits its new sign for a rise in visitors. What most weakens this conclusion?",
        "A major festival opened next door on the same day.",
        "The sign uses large letters.",
        "The store has one entrance.",
        "The sign is visible from the street.",
        "The festival supplies another plausible reason for increased foot traffic.",
    ),
    (
        "Conclusions",
        "Some analysts are mentors. Every mentor attends training. What must be true?",
        "Some analysts attend training.",
        "Every analyst is a mentor.",
        "Only analysts attend training.",
        "No mentor is an analyst.",
        "The analysts who are mentors must attend training.",
    ),
    (
        "Inference",
        "Only registered visitors may enter the lab. Neha entered with permission. What must be true?",
        "Neha was registered.",
        "Neha is a lab employee.",
        "All registered visitors entered.",
        "Neha registered that day.",
        "Registration is necessary for authorised entry. Its date is unspecified.",
    ),
    (
        "Analogy",
        "Thermometer is to temperature as stopwatch is to ___.",
        "elapsed time",
        "distance",
        "weight",
        "speed",
        "Each instrument measures the quantity paired with it directly.",
    ),
    (
        "Cause and effect",
        "People who use the study room score higher on average. Which claim is justified by this observation alone?",
        "Study-room use and higher scores are associated.",
        "The room causes higher marks.",
        "All top scorers use the room.",
        "Studying elsewhere lowers marks.",
        "A difference between groups alone cannot establish causation or a rule about every learner.",
    ),
    (
        "Main idea",
        "The team removed three approval steps. Turnaround fell from six days to four, while error rates were unchanged. Which heading fits best?",
        "Faster processing with stable error rates",
        "A sharp rise in errors",
        "More approvals slow the process",
        "Processing times stay the same",
        "The heading must capture both the reduction in days and the unchanged errors.",
    ),
    (
        "Conditions",
        "If a server overheats, the alarm sounds. The alarm did not sound. Assuming the rule always holds, what follows?",
        "The server did not overheat.",
        "The alarm was faulty.",
        "The server overheated briefly.",
        "The server was switched off.",
        "If overheating always implies an alarm, no alarm rules out overheating.",
    ),
    (
        "Conclusions",
        "No interns are supervisors. Some interns are designers. Which statement follows?",
        "Some designers are not supervisors.",
        "No designers are supervisors.",
        "Every designer is an intern.",
        "Some supervisors are interns.",
        "The overlapping group of designers and interns contains no supervisors.",
    ),
    (
        "Argument quality",
        "A survey of only morning-shift workers found 90% favour early starts. What limits using this result for all workers?",
        "Other shifts were excluded.",
        "The percentage is below 100.",
        "Surveys always give false answers.",
        "Morning shifts have fixed hours.",
        "The sample misses people on other shifts, whose preferences could differ.",
    ),
    (
        "Analogy",
        "Editor is to manuscript as proofreader is to ___. Choose the item being checked.",
        "text",
        "deadline",
        "office",
        "keyboard",
        "The relationship is between a person and the material they review.",
    ),
    (
        "Inference",
        "A notice says that at least one of the two servers is available. Server A is down. What follows?",
        "Server B is available.",
        "Both servers are down.",
        "A will return today.",
        "B is faster than A.",
        "With A unavailable, B must satisfy the minimum of one available server.",
    ),
)


def _numeric(topic, stem, answer, explanation):
    gaps = ((1, 3, 5), (-2, 1, 4), (-3, -1, 2), (-4, -2, -1))
    offsets = gaps[(answer + sum(map(ord, topic))) % len(gaps)]
    return (topic, stem, str(answer), *(str(answer + i) for i in offsets), explanation)


def _math(n):
    return (
        _numeric(
            "Percentages",
            f"How many students are in 15% of a group of {20 * n}?",
            3 * n,
            f"15% is 3/20. Multiply {20 * n} by 3/20 to get {3 * n}.",
        ),
        _numeric(
            "Profit and loss",
            f"An item costs Rs {8 * n} and is sold at a 25% profit. What is the selling price in rupees?",
            10 * n,
            f"Add a quarter of the cost, Rs {2 * n}, to Rs {8 * n}.",
        ),
        _numeric(
            "Ratio",
            f"A and B share {7 * n} points in the ratio 3 to 4. How many points does B get?",
            4 * n,
            f"There are seven equal parts of {n} points. B gets four parts.",
        ),
        _numeric(
            "Time and work",
            f"One worker takes {3 * n} days and another takes {6 * n} days for a job. How many days do they need together at constant rates?",
            2 * n,
            f"Add their daily rates, 1/{3 * n} and 1/{6 * n}. The sum is 1/{2 * n} of the job per day.",
        ),
        _numeric(
            "Speed",
            f"A car covers {3 * n} km in 45 minutes. What is its average speed in km/h?",
            4 * n,
            f"45 minutes is three quarters of an hour. Divide {3 * n} by 3/4.",
        ),
        _numeric(
            "Simple interest",
            f"What is the simple interest in rupees on Rs {100 * n} at 6% per year for two years?",
            12 * n,
            f"Multiply {100 * n} by 6/100 and then by 2. Interest is Rs {12 * n}.",
        ),
        _numeric(
            "Averages",
            f"The average of five scores is {n + 10}. Four of them total {4 * n + 36}. Find the fifth score.",
            n + 14,
            f"Subtract {4 * n + 36} from the total of {5 * n + 50}.",
        ),
        _numeric(
            "Permutations",
            f"From {n} applicants, one lead and a different deputy must be chosen. How many ordered selections are possible?",
            n * (n - 1),
            f"There are {n} choices for lead and {n - 1} remaining choices for deputy. Multiply them.",
        ),
        _numeric(
            "Probability",
            f"A bag contains {n} blue balls and {100 - n} red balls. For one uniform random draw, what is the probability of blue as a percentage?",
            n,
            f"There are 100 balls, of which {n} are blue. This gives {n}%.",
        ),
        _numeric(
            "Pipes",
            f"A pipe fills a tank in {n} hours and a drain empties it in {2 * n} hours. With both open at constant rates, how many hours to fill an empty tank?",
            2 * n,
            f"The net hourly rate is 1/{n} minus 1/{2 * n}, which is 1/{2 * n}.",
        ),
        _numeric(
            "Discounts",
            f"After a 20% discount a bag costs Rs {8 * n}. What was the marked price in rupees?",
            10 * n,
            f"The paid amount is 80% of the marked price. Multiply {8 * n} by 5/4.",
        ),
        _numeric(
            "Data interpretation",
            f"A team received {5 * n} tickets on Monday and {7 * n} on Tuesday. It closed {9 * n} of these by Tuesday evening. How many remain open?",
            3 * n,
            f"The team received {12 * n} in total. Subtract {9 * n} closed tickets.",
        ),
    )


def _logic(n):
    return (
        _numeric(
            "Number series",
            f"Continue the constant-step series {n}, {n + 4}, {n + 8}, {n + 12}, …",
            n + 16,
            "The common difference is four.",
        ),
        _numeric(
            "Alternating pattern",
            f"Starting at {n}, repeatedly add 3 and then double. What comes after {n}, {n + 3}, {2 * n + 6}, {2 * n + 9}?",
            4 * n + 18,
            f"The next operation is doubling {2 * n + 9}.",
        ),
        _numeric(
            "Ordering",
            f"Ria has rank {n} from the front and rank 7 from the back in a queue. How many people are in it?",
            n + 6,
            "Add both ranks and subtract one because Ria appears in both counts.",
        ),
        _numeric(
            "Directions",
            f"Walk {3 * n} m east, {4 * n} m north and {3 * n} m west. How far in metres are you from the start?",
            4 * n,
            "The east and west movements cancel. Only the northward distance remains.",
        ),
        _numeric(
            "Sets",
            f"Among {5 * n} trainees, {3 * n} know SQL, {3 * n} know Python and {2 * n} know both. How many know neither?",
            n,
            f"The union has {3 * n} + {3 * n} − {2 * n} = {4 * n} trainees. Subtract from {5 * n}.",
        ),
        _numeric(
            "Coding and decoding",
            f"A code replaces each number x with 2x + 3. What original number produced {2 * n + 3}?",
            n,
            f"Subtract 3 and divide {2 * n} by 2.",
        ),
        _numeric(
            "Positions",
            f"A row has {4 * n} seats numbered from the left. Ravi sits in seat {n}. What is his position counted from the right?",
            3 * n + 1,
            f"Subtract the left position from {4 * n}, then add one.",
        ),
        _numeric(
            "Family ages",
            f"Meera is twice as old as Kabir. Together they are {3 * n} years old. How old will Meera be in four years?",
            2 * n + 4,
            f"Kabir is {n}. Meera is {2 * n} now. Add four years.",
        ),
        _numeric(
            "Growing differences",
            f"The successive gaps are 2, 4, 6, 8 and so on. What comes next after {n}, {n + 2}, {n + 6}, {n + 12}?",
            n + 20,
            f"Add the next even gap of eight to {n + 12}.",
        ),
        _numeric(
            "Counting",
            f"Each of {n} colleagues shakes hands once with every other colleague. How many handshakes occur?",
            n * (n - 1) // 2,
            f"Each of {n} people meets {n - 1} others. Divide by two to avoid counting each pair twice.",
        ),
        _numeric(
            "Scheduling",
            f"The first bus leaves at 8 am. Another leaves every {n} minutes. How many minutes after 8 am does the fifth bus leave?",
            4 * n,
            "Five departures span four intervals.",
        ),
        _numeric(
            "Minimum guarantee",
            f"A drawer holds three colours of socks, {n} socks of each colour. What is the fewest draws without looking to guarantee {n} of one colour?",
            3 * (n - 1) + 1,
            f"At worst, draw {n - 1} of each colour first. The next sock completes a group of {n}.",
        ),
    )


def day_number():
    # One shared midnight boundary in India, even if the server runs in UTC.
    return int((time.time() + 19800) // 86400)


def priorities(attempts):
    """Use up to three recent graded visits for each skill in the selected role."""
    recent = {}
    for skill in SKILLS:
        rows = [
            r
            for a in attempts
            for r in a["sections"]
            if r["section"] == skill and not r["ungraded"]
        ][-3:]
        recent[skill] = cp.totals(rows)["percent"]
    return sorted(
        recent.items(), key=lambda pair: pair[1] if pair[1] is not None else 101
    )


def activity(attempts, today):
    """Count each skill once per practice day, even if a learner repeats a set."""
    visits = {}
    for attempt in attempts:
        day = attempt.get("practice_day")
        if attempt.get("mode") != MODE or type(day) is not int or not 0 <= day <= today:
            continue
        for row in attempt["sections"]:
            skill = row["section"]
            if skill in SKILLS and not row["ungraded"] and row["attempted"] > 0:
                visits.setdefault(day, set()).add(skill)
    # Leave yesterday's streak open until the learner has all of today to practise.
    end = today if today in visits else today - 1
    streak = 0
    while end - streak in visits:
        streak += 1
    return visits.get(today, set()), streak, sum(day > today - 7 for day in visits)


def sections(attempts, focus=None, *, covered=()):
    if focus in SKILLS:
        return (cp.Section(focus, 6, 8),)
    return tuple(
        cp.Section(skill, 3, 4)
        for skill, _ in priorities(attempts)
        if focus != REMAINING or skill not in covered
    )


def questions(plan, section, day):
    """Keep the question set and answer order stable for each role and day."""
    key = f"{plan.company}|{plan.role}|{section.name}".encode()
    seed = int.from_bytes(hashlib.sha256(key).digest()[:4], "big")
    n = 5 + (seed + day) % 15
    bank = {
        cp.ENGLISH: ENGLISH_ITEMS,
        cp.VERBAL: VERBAL_ITEMS,
        cp.MATH: _math(n),
        cp.LOGIC: _logic(n),
    }[section.name]
    items = []
    for offset in range(section.count):
        topic, stem, answer, b, c, d, explanation = bank[
            (seed + 3 * day + offset) % len(bank)
        ]
        choices = [answer, b, c, d]
        order = hashlib.sha256(key + f"/{day}/{offset}".encode()).digest()
        choices = [choices[i] for i in sorted(range(4), key=lambda i: order[i])]
        options = dict(zip("abcd", choices))
        items.append(
            {
                "qno": offset + 1,
                "type": "single_mcq",
                "ques": stem,
                "options": options,
                "correct": "abcd"[choices.index(answer)],
                "explanation": explanation,
                "topic": topic,
            }
        )
    return items


def pace(attempts):
    results = []
    for skill in SKILLS:
        rows = [
            r
            for a in attempts
            for r in a["sections"]
            if r["section"] == skill
            and not r["ungraded"]
            and type(r.get("correct")) is int
            and 0 <= r["correct"] <= r["attempted"]
        ][-3:]
        if not rows:
            continue
        totals = cp.totals(rows)
        attempted = totals["attempted"]
        results.append(
            {
                "Skill": skill,
                "Attempted": attempted,
                "Skipped": totals["possible"] - attempted,
                "Accuracy %": round(
                    100 * sum(r["correct"] for r in rows) / attempted, 1
                )
                if attempted
                else None,
                "Seconds per answer": round(totals["seconds"] / attempted, 1)
                if attempted
                else None,
            }
        )
    return results
