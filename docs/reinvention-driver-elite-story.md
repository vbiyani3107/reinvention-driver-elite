# Reinvention Driver Elite: getting Nexlara's deals approved the first time

## The company and the problem

Nexlara Technologies is a Frankfurt-based enterprise software company with about €620M in annual recurring revenue. It sells cloud HR, ERP and analytics software across five regions. Leadership wants 18% growth this year, roughly €110M of new recurring revenue. They're also changing how they sell: today about 80% of software revenue comes from one-off perpetual licences, and within five years they want 80% to come from subscriptions and pay-per-use consumption.

The process that stands between a customer saying "yes" and Nexlara booking the deal is slowing all of this down. It takes 9.2 days on average to get a quote approved. Nearly half of quotes are rejected the first time. Sellers spend 6.4 hours of admin on every deal. Nexlara estimates it loses about €25M of recurring revenue a year because deals stall in approval.

We were brought in as a reinvention pod, a mixed team of strategy and engineering people. The brief wasn't to tune the old process. It was to rethink it from scratch, show the new way working, and prove it's worth backing.

## A deal's journey today

The clearest way to see the problem is to follow one seller. Lars is a senior account executive. A customer is interested, so he builds a price offer in an Excel template and sends it within a day. Then the real work starts. He opens the quoting tool, D365 CPQ, and re-types every product line from Excel by hand. The system quietly adds an AI capacity product the customer never asked for, at a price that doesn't match his offer. One of his subscription lines is missing a stand-alone selling price, which the accounting rules (ASC 606) require. The system shows warning flags written in technical jargon with no hint of how to fix them, so he asks a support colleague to decode them.

He submits. About ten days later the quote comes back rejected. Often there's no comment at all, or just "Please address the flagged items." He fixes one line, and every check restarts from zero. The approver can't see what changed, so they review the whole deal again. At quarter end, when everyone submits at once, approvers are overwhelmed. Some deals miss the quarter, and some get pushed through on a phone call that never makes it into the system.

Every part of this is someone doing their job. The system as a whole is what's broken.

## What the data told us

We didn't take the problem statement at face value. We analysed the sample data: 120 opportunities, 85 quotes, 355 product lines, 174 warning flags and 300 approval events. Four findings shaped our whole story.

**First, most rejections are preventable.** 41 of the 49 rejected quotes were rejected for things a system could have caught before submission: data errors, missing contract terms, unresolved flags, broken phasing rules, prices below the floor, missing justification. Only 8 needed real human judgement. **The process doesn't fail at approval. It fails at preparation.**

**Second, the process fails most on the deals Nexlara needs most.** About 60% of subscription quotes were rejected, against 17% of perpetual ones. The approval process was built for the old business model. As Nexlara moves to subscriptions, it will get worse unless it changes.

**Third, the existing AI isn't helping.** Nexlara has a machine-learning score meant to predict whether a quote will be approved. It averages 0.53 on approved and rejected quotes alike. It can't tell them apart, so sellers rightly ignore it.

**Fourth, the feedback loop is broken.** 40% of rejections come with no reason at all. If a seller doesn't know why a deal failed, it fails again. That explains the repeated resubmissions.

We also questioned the targets, as the brief asked. Some don't add up: a 54% first-pass rate can't coexist with a median of 1.8 resubmissions, and a median of 0.5 isn't possible for whole numbers. The €25M "lost to delay" also looks like the same money as the €25M renewal churn figure, so we count it once.

## The idea: get to yes the first time

Our whole approach rests on one idea: **get the quote approved the first time**, because that one lever drives all the others. If a quote is right the first time, there are fewer resubmissions. Fewer resubmissions mean shorter approval times, and shorter approval times mean less lost revenue. Auto-approving simple deals and cutting seller admin speed things up further. Five of the six headline KPIs are levers; the sixth, lost revenue, is the result.

We reinvented the process in three layers.

**Process.** Checks move from after submission to before it. Before Lars submits, the system tells him whether the quote will pass, what needs fixing, or whether it genuinely needs an approver's judgement. Accounting compliance is checked while the quote is being built. Deals are routed by risk: clean, standard deals below an agreed value and risk threshold are approved automatically. Larger or riskier deals still go through the full approval-authority chain, which stays non-negotiable. When a quote changes, only the affected approvers see it again. Every decision, waiver and fix is logged with who, when and why.

**People.** Lars builds the quote once and stays in charge. Agents suggest fixes, and he accepts or rejects them. The support team (FBS), today pulled into 81% of deals, moves from chasing errors to handling real exceptions and coaching. Approvers stop reviewing obvious mistakes and see only deals that need judgement, with a one-screen summary of what's unusual and why. The commercial finance team sets the rules and guardrails the agents follow.

**Technology.** Agents work inside Nexlara's existing Microsoft platform, not around it:
- a quote preparation agent that builds the quote from the offer
- a deal health agent that explains each flag in plain language and proposes the fix
- a compliance agent that checks selling prices and licence rules
- a routing agent that sends each quote to the right approver, or approves it automatically

The quoting tool stays the system of record. Side tools such as the offline phasing model and the policy chatbot fold into one experience.

On top sits a **conversational layer**, one front door to every deal. Anyone can ask in plain language. Lars asks why his quote was rejected and tells it to fix the phasing. The finance manager asks for every deal waiting more than ten days with open issues, or this week's approval report. The CRO asks how much revenue is stuck in approval. Each system stays where it is, but they're connected, so the answer comes from one place. Changes need the user's confirmation, are written back to the system of record, and are logged. Nothing is hard-deleted, and no agent can approve beyond its authority.

## Day 90: what changed

Our mission frames us as a pod at the end of our first 90 days, showing a future state that already works. To prove it, we replay the real sample quotes through the new pre-check. This is a replay on synthetic data, and we say so clearly.

In the replay, first-pass approval rises from 33% to 82%, meeting the 80% target. About 401 approval days, spent on rejections that never needed to happen, disappear. Subscription lines reaching approvers without a selling price drop from 17 to zero. Rejections without a reason drop from 40% to zero, because the system always states one.

## What it's worth

We keep three kinds of value separate so we never oversell.

- **Hard value:** recurring revenue protected from delay, up to about €20M a year if lost revenue falls from €25M to under €5M.
- **Capacity value:** about 3.9 hours back per deal for every seller, and support cost per quote falling from €380 towards €150. That time only counts if it goes back into selling, so we present it as capacity, not a cost cut.
- **Risk and strategic value:** a full audit trail, fairer and more consistent approvals, fewer offline bypasses, and a process ready for subscription selling. That's hard to price but matters a lot to the CFO and the board.

## What we found that we didn't fix

The data is messy on purpose, and the mission says to recommend fixes, not perfect the data. So we handed Nexlara ten recommendations, each with an owner. Examples: no product should be sellable without a published selling price. No rejection should be allowed without a reason. The machine-learning score should be re-validated or retired. Customer accounts need one shared ID across systems. Every offline approval should be captured as a record.

## The next 90 days

Next we'd turn on auto-approval for pre-approved standard configurations, re-approve only what changed, and capture offline approvals. We'd expand from DACH to North America and then the other regions. And we'd reuse the same engine to rescue at-risk renewals: the data already shows seven high-risk renewals worth €6.2M with no renewal executive engaged.

From leadership we need four things: agree the auto-approval threshold, publish the missing selling prices, name owners for the agents' rules and guardrails, and confirm any effect on how and when sellers are paid commission.

## How our pod works

We're RDE Pod 1, five people working as one embedded pod (roster: `docs/team/rde-pod-roster.md`):
- **Aymedy Galias, Pod Lead** (also Change Lead): sets the scope and sequence, and owns adoption.
- **A. Kasperek-Karwowska, Process FDE** (Domain & Process Reinventor, also Value Architect): redesigns the workflow and builds the business case.
- **Vinaykumar Biyani, Platform Architect** (Ecosystem Architect, also Full-Stack FDE): designs the platform on Microsoft Foundry and how the agents fit D365, decides which model does what, and builds the agents and the demo with Neil.
- **Neil McKenzie, Full-Stack FDE (Azure):** builds the agents and the demo.
- **Sowmya Pillai, Data Specialist:** connects the data, derives the metrics and writes the tests and guardrails.

## The one line to remember

Nexlara's deals aren't lost at approval; they're lost before anyone presses submit. Reinvention Driver Elite catches the problem early, explains it in plain language, lets simple deals through automatically and keeps people in charge of real decisions. That gives sellers time back, protects revenue, and makes the move to subscriptions possible.

On the question you'll be asked after the build sprint, disrupt or defend: we're not polishing an old process. We're replacing preparation by hand with preparation by agents, so approval becomes an exception rather than a queue. A competitor without this process would look like this.
