# Version boundaries

The Generate dialog confirms acceptance and sends the reviewed mapping version. Stale versions are rejected. The server records review and generation separately in one transaction for initial recommendations. Direct API callers should explicitly send `reviewed=true` and `mappingVersion`. For compatibility, a bare Generate command accepts the current saved mapping. It can never activate a deployment.

Each workspace has one selected source and target for mapping. Recommendations and manual saves create new mapping versions. Preview accepts an unsaved mapping and executes without writes. Generating a version means accepting the current saved rules. The server validates those rules against both connector snapshots and creates a draft with a manual trigger, simulated write permission and bounded retry settings. Adapter specifications are immutable and never consume replacement rules from the deployment request.

A connector or mapping change requires a fresh draft to release it. Editing a mapping never modifies the specification of an already running deployment. Only a simulated destination with write permission can receive records.
