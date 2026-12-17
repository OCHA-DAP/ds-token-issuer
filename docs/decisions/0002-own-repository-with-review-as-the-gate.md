---
status: "accepted"
date: 2026-12-17
deciders: Zack Arno
consulted: Tristan Downing
---

# The issuer lives in its own repository, and review on main is its gate

Amends [ADR-0001](0001-keyless-sas-token-issuer.md), which named the folder
`token-issuer/` of `OCHA-DAP/ds-geospatial-impact-estimates` as the code's home.

## Context and Problem Statement

The issuer started inside the satellite damage viewer's repository because that viewer
was its first user. By December 2026 it served five apps from three repositories. People
adding an app had to find a folder in an unrelated repository, and its deploy script was
maintained by whoever last needed it. From 15 October to 17 December 2026 nobody on the
team could deploy at all, and it took two months to notice why, in part because the
service had no owner and no checks of its own.

The service is also security-sensitive in a way its old home did not reflect. Its
address is open to anyone, and the code that is deployed runs as an identity that can
read the whole `imb0chd0dev` storage account. One allow-list entry makes a folder
public. Nothing in the old repository was set up around that: a change to the
allow-list was handled like any other change to the viewer.

## Decision Drivers

* One obvious place to add an app, for any repository's page.
* Every change that can publish data is approved by a second person.
* Only approved code reaches the live service.
* Checks that fit this service: the response contract, what a pass allows, the allow-list.

## Considered Options

1. Stay in `ds-geospatial-impact-estimates`.
2. Its own repository, `OCHA-DAP/ds-token-issuer`, with required review on `main`.
3. Move it into the team knowledge base repository.

## Decision Outcome

Option 2. The code and its history moved here on 17 December 2026. `main` has a ruleset:
changes arrive by pull request, need an approval from a code owner, and must pass the
three CI jobs. The deploy script refuses a commit that is not on `origin/main`. Together
these make "a code owner approved it" the condition for a folder becoming public.

The Function App, its address and the response did not change, so no page had to change.

### Consequences

* Good, because adding an app is one pull request in one known place.
* Good, because the approval is enforced by GitHub, not by habit.
* Good, because the service has tests and a daily check of its own.
* Bad, because every change now waits for a second person, including urgent ones. With
  two code owners, one being away leaves a single approver.
* Bad, because the review only covers this repository. Anyone with Website Contributor
  on the Function App can still change the live app directly in Azure. The gate is on
  what the team does by routine, not a technical barrier against a team member.

## Pros and Cons of the Options

### Stay in ds-geospatial-impact-estimates

* Good, because nothing moves.
* Bad, because required review on that repository's `main` would slow all the viewer's
  work to protect one folder, and without it the allow-list has no enforced review.
* Bad, because the service keeps looking like part of one product.

### The knowledge base repository

* Good, because the whole team already works there.
* Bad, because that repository is documentation with frequent, lightly reviewed changes,
  the opposite of what a security gate needs.
