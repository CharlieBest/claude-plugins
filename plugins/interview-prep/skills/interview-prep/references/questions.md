# Question bank

Levels: J = junior, M = mid, S = senior. The interviewer adapts details and holds information back until asked.

## FDE (Forward Deployed Engineer)
1. **Hallucinating support bot (M):** A hotel group deployed an LLM assistant for guest questions. It sometimes invents room rates and cancellation terms, and the COO wants it fixed "this week". *Hidden:* rates live in a PMS with a rate-limited API, terms differ per property, and there are no evals.
2. **Document extraction at a law firm (M/S):** They want contracts summarised and key clauses extracted into their matter system. Security insists data can't leave the UK, and partners don't trust AI. *Hidden:* 40% of documents are scanned PDFs, and success means hours saved per matter.
3. **Agent with tool access (S):** A logistics customer wants an agent that can rebook deliveries through their internal API. *Hidden:* the API has no idempotency keys, and a previous pilot double-booked trucks.
4. **The vague exec ask (J/M):** "We want to use AI to improve customer experience." You have a 30-minute discovery call with the head of operations. Run it.
5. **Pilot stalled (S):** Six weeks into a pilot, usage is low and the champion has gone quiet. The renewal decision is in four weeks.
6. **Live debug (M):** The customer's RAG app works in staging but returns irrelevant answers in production. You have logs and 30 minutes on a call with their engineer.
7. **Cost blow-up (M):** The customer's monthly LLM bill tripled after launch. Find out why and fix it without hurting quality.

## Platform engineering
1. **Golden path (M):** 60 developers across 25 services, each team deploying differently, onboarding takes three weeks. Design the paved road.
2. **Multi-tenant Kubernetes (S):** Design a shared cluster platform for 15 teams with different compliance needs. Cover tenancy, network policy, quotas and upgrades.
3. **Terraform at scale (M):** 200 Terraform root modules, drift everywhere, and an apply took down production DNS last month. Fix the workflow.
4. **CI is slow (J/M):** Pipelines take 45 minutes and are flaky. Developers merge without waiting. What do you do, and in what order?
5. **Internal developer portal (M/S):** Leadership wants Backstage. Should you build it? What's in v1, and how do you measure success?
6. **MSP platform (M):** An MSP manages firewalls and Microsoft 365 for 80 hospitality clients by hand. Design a platform for config-as-code, change approval and drift detection across all of them.
7. **Secrets sprawl (M):** Secrets are in .env files, CI variables and a wiki page. Design the migration to a proper secret manager with zero downtime.

## System design
1. **LLM gateway (M/S):** Route requests across several model providers with per-team budgets, rate limits, caching, PII redaction and fallbacks.
2. **Webhook delivery service (M):** Reliable, ordered-per-customer delivery with retries, signing and a replay UI.
3. **Rate limiter (J/M):** A distributed rate limiter for a public API: per key, per IP, burst and sustained.
4. **Booking system (M):** Table reservations for a restaurant group: availability, no double booking, deposits, peak loads on Friday at 6pm.
5. **Log search for 1,000 firewalls (S):** Ingest, retention, search and alerting, with tenant isolation per client.
6. **Notification system (M):** Email, SMS and push with preferences, quiet hours and deduplication.

## Coding (practical)
1. Merge overlapping booking intervals and find free slots for a party of N.
2. Parse firewall rules and find rules shadowed by an earlier, broader rule.
3. An LRU cache with TTL.
4. Token-bucket rate limiter, with tests.
5. Given service dependency edges, return a safe deploy order and detect cycles.
6. Stream a large log file and report the top-K IPs by failed logins in the last hour.
7. Diff two JSON configs and output a human-readable change list.

## Behavioural (any loop)
- Tell me about an outage you handled. What did you change afterwards?
- A customer asked for something you thought was wrong. What did you do?
- Something you automated that saved real time: how did you get people to adopt it?
- A time you had to learn a new technology quickly to deliver.
- A time you made a mistake in production.
