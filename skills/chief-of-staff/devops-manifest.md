# The DevOps manifest

The global rules' `## DevOps manifest` binds every session. These are the lead's steps around it, steering each phase the user starts, before and as it runs:

- **When the user runs `to-spec`**: the spec names every feature it adds, changes or removes, each by its manifest entry, or as new.
- **When the user runs `to-tickets`**: before the user approves the breakdown, each ticket that adds, changes or removes a feature carries "update the manifest entry" as an acceptance criterion, and the slice's last ticket (the one the others block) carries moving every entry the slice touched to its next status, being built to shipped and being removed to removed.
- **In a project without one**: offer the user a manifest, built as a ticket of its own: one file listing every feature with its lifecycle status (planned, being built, shipped, being removed, removed), its owning area, what it does and what it needs, where it was decided and what replaces it, in an industry-standard format the project settles by research. File the user's answer, dated, in the project's wiki folder, and make the offer only where the wiki holds no answer yet.
