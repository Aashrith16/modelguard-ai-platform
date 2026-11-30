# Day 2 pre-call feature audit

The scoring instant is immediately before a marketing call. The conservative contract retains ten fields for which a client or prior-campaign snapshot can plausibly supply inputs. The official archive's `bank-additional-names.txt` documents field meanings and source chronology. It leaves point-in-time joins, economic vintages and customer identities unverified. The 19-feature model is a diagnostic comparison only. [Official UCI Bank Marketing archive and documentation](https://archive.ics.uci.edu/dataset/222/bank+marketing)

## Production contract

- `age` is an integer client age. Use age as known on the call date. An age recomputed as of extraction can introduce temporal leakage.
- `job`, `marital` and `education` are categorical occupation, marital status and education. Each requires the saved client snapshot. Updating past rows with newer client attributes would leak future information. Values of `unknown` represent unavailable source categories.
- `default`, `housing` and `loan` are categorical credit default, housing loan and personal loan status. Each must come from the client snapshot before scoring. Later financial changes or loan outcomes would be temporal leakage. Preserve the source's `unknown` categories.
- `pdays` is integer days since a prior campaign contact. The sentinel 999 means no prior contact and remains explicit. Derive the value from earlier contacts at scoring time.
- `previous` is an integer count of prior campaign contacts. Zero indicates none. Counting current or future campaign calls would leak information.
- `poutcome` is the categorical result of the previous campaign. `nonexistent` means no previous campaign outcome. It is eligible only if the earlier campaign already closed and the outcome predates scoring. Linking a current result would be direct target leakage.

## Diagnostic-only fields and exclusions

- `contact`, `month` and `day_of_week` are categorical channel, calendar month and weekday for the observed call. A verified schedule could provide them before scoring. The dataset records realized values and cannot verify that the intended schedule was available or unchanged.
- `campaign` is the integer count including the observed call. A live system could derive it from actual earlier contacts plus the upcoming attempt. The historical count's event-time lineage is unavailable. Retrospective counters can silently include later attempts.
- `emp.var.rate`, `cons.price.idx`, `cons.conf.idx`, `euribor3m` and `nr.employed` are decimal employment variation, consumer prices, consumer confidence, three-month Euribor and employment indicators. None has per-row verified publication time, revision vintage or as-of join metadata. Later releases and revisions may encode temporal information. All five are diagnostic-only.
- `duration` is integer completed call duration and excluded from both contracts as post-call information. `y` is the subscription label and forbidden in all inference inputs.

Numeric nulls use fold-local medians. Categorical nulls use `unknown`; the literal category is preserved, and unseen categories yield zero indicators for that field. The source's integer markers and categorical outcome markers have their own semantics and are not imputed. Neither contract establishes causal effects or real-time source compliance. Age and other client attributes also require suitability and fairness review for real deployment.
