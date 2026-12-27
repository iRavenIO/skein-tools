# The catalog

skein-tools knows these packages. The catalog is data in `src/skein_tools/catalog.py`; a test checks every class path against the installed packages, so a rename in skein-drivers fails here.

## Repositories

| Key | Repository | Subdirectory |
|---|---|---|
| core | `https://github.com/iRavenIO/Skein` | none |
| drivers | `https://github.com/iRavenIO/skein-drivers` | `packages/<name>` |
| steps | `https://github.com/iRavenIO/skein-steps` | `packages/<name>` |
| platform | `https://github.com/iRavenIO/skein-platform` | `packages/<kind>s-<name>` |
| tools | `https://github.com/iRavenIO/skein-tools` | none |

## Drivers

| Binding | Provider | Package | Extra | `use` |
|---|---|---|---|---|
| `files` | `local` (default) | `skein-drivers-files` | none | `skein_drivers_files:LocalFiles` |
| `files` | `s3` | `skein-drivers-s3` | none | `skein_drivers_s3:S3Files` |
| `search` | `local` (default) | `skein-drivers-search` | none | `skein_drivers_search.local:LocalSearch` |
| `model` | `openai` | `skein-drivers-model` | `openai` | `skein_drivers_model.openai:OpenAIModel` |
| `model` | `anthropic` | `skein-drivers-model` | `anthropic` | `skein_drivers_model.anthropic:AnthropicModel` |
| `model` | `minimax` | `skein-drivers-model` | `minimax` | `skein_drivers_model.minimax:MiniMaxModel` |
| `model` | `gemini` | `skein-drivers-model` | `gemini` | `skein_drivers_model.gemini:GeminiModel` |
| `speech` | `openai` | `skein-drivers-model` | `openai` | `skein_drivers_model.openai:OpenAISpeech` |
| `speech` | `minimax` | `skein-drivers-model` | `minimax` | `skein_drivers_model.minimax:MiniMaxSpeech` |
| `decide` | `typesafe` (default) | `skein-drivers-decide` | none | `skein_drivers_decide.typesafe:TypeSafeDecide` |
| `decide` | `openrouter` | `skein-drivers-decide` | none | `skein_drivers_decide.typesafe:OpenRouterDecide` |
| `decide` | `perplexity` | `skein-drivers-decide` | none | `skein_drivers_decide.typesafe:PerplexityDecide` |
| `decide` | `openai` | `skein-drivers-decide` | none | `skein_drivers_decide.openai:OpenAIDecide` |
| `vectors` | `sqlite` (default) | `skein-drivers-vectors` | none | `skein_drivers_vectors.sqlite:SqliteVectors` |
| `forecast` | `local` (default) | `skein-drivers-forecast` | none | `skein_drivers_forecast:LocalForecast` |
| `http` | `api` (default) | `skein-drivers-http` | none | `skein_drivers_http:HttpApi` |
| `graphql` | `api` (default) | `skein-drivers-graphql` | none | `skein_drivers_graphql:GraphQLApi` |
| `shell` | `local` (default) | `skein-drivers-shell` | none | `skein_drivers_shell:LocalShell` |
| `email` | `smtp` (default) | `skein-drivers-email` | none | `skein_drivers_email:SmtpEmail` |
| `github` | `api` (default) | `skein-drivers-github` | none | `skein_drivers_github:GitHubApi` |
| `gitlab` | `api` (default) | `skein-drivers-gitlab` | none | `skein_drivers_gitlab:GitLabApi` |
| `jira` | `api` (default) | `skein-drivers-jira` | none | `skein_drivers_jira:JiraApi` |
| `slack` | `api` (default) | `skein-drivers-slack` | none | `skein_drivers_slack:SlackApi` |
| `mcp` | `client` (default) | `skein-drivers-mcp` | none | `skein_drivers_mcp:McpClient` |
| `argo_cd` | `api` (default) | `skein-drivers-argo-cd` | none | `skein_drivers_argo_cd:ArgoCdApi` |
| `argo_workflows` | `api` (default) | `skein-drivers-argo-workflows` | none | `skein_drivers_argo_workflows:ArgoWorkflowsApi` |
| `artifactory` | `api` (default) | `skein-drivers-artifactory` | none | `skein_drivers_artifactory:ArtifactoryApi` |
| `azure_devops` | `api` (default) | `skein-drivers-azure-devops` | none | `skein_drivers_azure_devops:AzureDevopsApi` |
| `bitbucket` | `api` (default) | `skein-drivers-bitbucket` | none | `skein_drivers_bitbucket:BitbucketApi` |
| `confluence` | `api` (default) | `skein-drivers-confluence` | none | `skein_drivers_confluence:ConfluenceApi` |
| `discord` | `api` (default) | `skein-drivers-discord` | none | `skein_drivers_discord:DiscordApi` |
| `gitea` | `api` (default) | `skein-drivers-gitea` | none | `skein_drivers_gitea:GiteaApi` |
| `jenkins` | `api` (default) | `skein-drivers-jenkins` | none | `skein_drivers_jenkins:JenkinsApi` |
| `linear` | `api` (default) | `skein-drivers-linear` | none | `skein_drivers_linear:LinearApi` |
| `mattermost` | `api` (default) | `skein-drivers-mattermost` | none | `skein_drivers_mattermost:MattermostApi` |
| `nexus` | `api` (default) | `skein-drivers-nexus` | none | `skein_drivers_nexus:NexusApi` |
| `notion` | `api` (default) | `skein-drivers-notion` | none | `skein_drivers_notion:NotionApi` |
| `oci` | `api` (default) | `skein-drivers-oci` | none | `skein_drivers_oci:OciApi` |
| `sentry` | `api` (default) | `skein-drivers-sentry` | none | `skein_drivers_sentry:SentryApi` |
| `snyk` | `api` (default) | `skein-drivers-snyk` | none | `skein_drivers_snyk:SnykApi` |
| `sonarqube` | `api` (default) | `skein-drivers-sonarqube` | none | `skein_drivers_sonarqube:SonarQubeApi` |
| `teams` | `api` (default) | `skein-drivers-teams` | none | `skein_drivers_teams:TeamsApi` |
| `telegram` | `api` (default) | `skein-drivers-telegram` | none | `skein_drivers_telegram:TelegramApi` |
| `youtrack` | `api` (default) | `skein-drivers-youtrack` | none | `skein_drivers_youtrack:YouTrackApi` |

`skein-drivers-vectors` compiles a C file when it is installed.

`queue` (`skein-drivers-queue`) and `sql` (`skein-drivers-sql`) have a contract and no provider here: a project brings its own class.

The model profiles (`deepseek`, `kimi` and others) are not in this table. They are read from `profiles.yaml` of the installed `skein-drivers-model`. A profile's `api` says which provider takes it: `openai` or `anthropic`.

Contracts, for `fake:` bindings: `files` → `skein_drivers_files:Files`, `search` → `skein_drivers_search:Search`, `model` → `skein_drivers_model:Model`, `speech` → `skein_drivers_model:Speech`, `decide` → `skein_drivers_decide:Decide`, `vectors` → `skein_drivers_vectors:Vectors`, `forecast` → `skein_drivers_forecast:Forecast`, `http` → `skein_drivers_http:Http`, `graphql` → `skein_drivers_graphql:GraphQL`, `shell` → `skein_drivers_shell:Shell`, `email` → `skein_drivers_email:Email`, `github` → `skein_drivers_github:GitHub`, `gitlab` → `skein_drivers_gitlab:GitLab`, `jira` → `skein_drivers_jira:Jira`, `slack` → `skein_drivers_slack:Slack`, `mcp` → `skein_drivers_mcp:Mcp`, `argo_cd` → `skein_drivers_argo_cd:ArgoCd`, `argo_workflows` → `skein_drivers_argo_workflows:ArgoWorkflows`, `artifactory` → `skein_drivers_artifactory:Artifactory`, `azure_devops` → `skein_drivers_azure_devops:AzureDevops`, `bitbucket` → `skein_drivers_bitbucket:Bitbucket`, `confluence` → `skein_drivers_confluence:Confluence`, `discord` → `skein_drivers_discord:Discord`, `gitea` → `skein_drivers_gitea:Gitea`, `jenkins` → `skein_drivers_jenkins:Jenkins`, `linear` → `skein_drivers_linear:Linear`, `mattermost` → `skein_drivers_mattermost:Mattermost`, `nexus` → `skein_drivers_nexus:Nexus`, `notion` → `skein_drivers_notion:Notion`, `oci` → `skein_drivers_oci:Oci`, `sentry` → `skein_drivers_sentry:Sentry`, `snyk` → `skein_drivers_snyk:Snyk`, `sonarqube` → `skein_drivers_sonarqube:SonarQube`, `teams` → `skein_drivers_teams:Teams`, `telegram` → `skein_drivers_telegram:Telegram`, `youtrack` → `skein_drivers_youtrack:YouTrack`, `queue` → `skein_drivers_queue:Queue`, `sql` → `skein_drivers_sql:Sql` (check each against the packages' entry points `skein.drivers`; fix the table here if one differs).

The default `model` provider for hints is `anthropic`; with `--model fake`, init binds a fake.

## Step packages

| Key | Package | Needs the bindings |
|---|---|---|
| `data` | `skein-steps-data` | `files` |
| `ai` | `skein-steps-ai` | `files`, `model`, `search` ; only for some steps, and not bound by init: `speech` (`transcribe`, `transcribe_with_timings`, `speak`), `decide` (`classify`, `classify_at`, `screen_text_at`, which use `model` without it), `forecast` (`forecast`), `vectors` (`index_vectors`, `retrieve_similar`) |
| `http` | `skein-steps-http` | `http` |
| `email` | `skein-steps-email` | `email` |
| `github` | `skein-steps-github` | `github` |
| `gitlab` | `skein-steps-gitlab` | `gitlab` |
| `jira` | `skein-steps-jira` | `jira` |
| `slack` | `skein-steps-slack` | `slack` |
| `mcp` | `skein-steps-mcp` | `mcp` |

The "needs" column is read from the packages' steps when they are installed (`skein catalog --format json`, the drivers each step declares); the table is the fallback before installation, and a test checks that the two agree.

## Services

`skein add service` writes one class, `skein_drivers_local:ModelServer` of `skein-drivers-local`. Its runner is also the extra of the package.

| Runner | Serves the contract | Also needed |
|---|---|---|
| `ollama` (default) | `model` | Ollama on the machine |
| `transformers` | `forecast` | the package `timestral` of Mistral, at the commit that the runner names |

Tests compare the runners, the settings and that commit with the installed package.

## Platform

| Kind | Name | Package | Registered in |
|---|---|---|---|
| executor | `docker` | `skein-executors-docker` | `skein.executors` |
| store | `s3` | `skein-stores-s3` | `skein.stores` |
| tracer | `otlp` | `skein-tracing-otlp` | `skein.tracers` |

A test compares the table with the entry points of the installed packages. `kubernetes` is postponed and not in the catalog. The repository is private: `uv` needs access to it on GitHub.

## Trigger writers

| Writer | Package | Accepts the `START` steps of |
|---|---|---|
| `gitlab-ci` | `skein-drivers-gitlab` | `skein-steps-gitlab`, and schedules |
| `github-actions` | `skein-drivers-github` | `skein-steps-github`, and schedules |

`skein trigger init` names the package when a line needs a writer that is not installed. `crontab` is in the core. There is no writer for Kubernetes: that part is postponed.
