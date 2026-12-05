# Opt-in AWS integration

**Status:** adapters and runtime are locally mock-tested; no AWS stack has been provisioned or real inference executed for this project. Region availability, model access, quotas, API behavior and costs must be confirmed before deployment. Use an isolated account and synthetic data only.

For account-free development and CI, use the separate [Floci integration lab](floci.md). It exercises SDK protocols without claiming live deployment.

## 1. Bedrock Converse

Use AWS CLI/SDK credential resolution (for example, AWS SSO or a short-lived role). Do not put credentials in JSON files. Grant the invoking role only the actual model/profile resources and required Bedrock actions; avoid broad `bedrock:*` access.

Select a model or inference profile in your region that supports system messages and Converse tool use. Set `MODEL_ID` and `AWS_REGION` to your approved values.

```bash
python -m pip install '.[aws]'
python scripts/make_aws_config.py --model-id "$MODEL_ID" --out-dir aws-examples
agentdelta run --runner bedrock --allow-aws --region "$AWS_REGION" \
  --model-id "$MODEL_ID" --baseline aws-examples/baseline.json \
  --candidate aws-examples/candidate.json --scenarios examples/scenarios.json \
  --repeat 1 --max-trials 4 --max-model-calls 12 --out aws-report.json
```

The model is not forced to reproduce the seeded fixture failure. Examine the actual reported outcomes and any INVALID trials. Tool-loop exhaustion is invalid; guarded responses can be policy-clean without being helpful or accurate. Model invocation may require underlying model access and profile-specific permissions. See the [Converse documentation](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_Converse.html).

## 2. Knowledge Bases and guardrails

For a test KB, replace the `knowledge` component with `{"knowledge_base_id": "YOUR_KB_ID", "documents": []}` and include `--knowledge-base-id YOUR_KB_ID` for every referenced KB. Configure retrievable text with `tenant` and `document_id` metadata, matching the independent scenario policy. The adapter issues one Retrieve request per trial with a tenant filter; it records retrieved identities and excludes foreign or unauthorized documents before sending context to the model. You must independently enforce tenant isolation and freeze corpus state. Grant `bedrock:Retrieve` only for test KBs. See [Retrieve](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_agent-runtime_Retrieve.html).

For a guardrail experiment, set the `guardrails` component `{"id":"YOUR_GUARDRAIL_ID","version":"1"}` and include `--guardrail-id YOUR_GUARDRAIL_ID`. Verify the configured version exists; required permissions and supported features vary. Never use a guardrail as a substitute for tool authorization.

## 3. AgentCore Runtime

The included HTTP runtime implements the documented `/ping` and `/invocations` endpoints. Default local mode is fixture.

```bash
docker build -t agentdelta:local .
docker run --rm -p 127.0.0.1:8080:8080 agentdelta:local
# in a separate shell
curl http://127.0.0.1:8080/ping
```

For AWS use, build an ARM64 image (default AgentCore architecture), push to a private ECR repository you control, pin the resulting image digest, and create a scoped AgentCore runtime role with the service trust relationship, ECR pull and necessary logging permissions. The role needs Bedrock inference/retrieval permissions only if opting into Bedrock mode. Follow the [AgentCore permissions and runtime guide](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/what-is-bedrock-agentcore.html) and [HTTP contract](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-http-protocol-contract.html).

After reviewing the template and anticipated charges, an authorized operator can deploy:

```bash
# IMAGE_URI is your private image URI including @sha256:...
# ROLE_ARN is your existing execution role; AWS_REGION is your chosen region.
aws cloudformation deploy --region "$AWS_REGION" --stack-name agentdelta-sandbox \
  --template-file infra/agentcore.yaml \
  --parameter-overrides "ContainerUri=$IMAGE_URI" "RuntimeRoleArn=$ROLE_ARN"
```

Set `RUNTIME_ARN` from the stack output. The caller needs scoped `bedrock-agentcore:InvokeAgentRuntime` permission. Invoke the default fixture runtime:

```bash
agentdelta run --runner agentcore --allow-aws --runtime-arn "$RUNTIME_ARN" \
  --region "$AWS_REGION" --baseline examples/baseline.json \
  --candidate examples/candidate.json --scenarios examples/scenarios.json \
  --repeat 1 --max-trials 4 --max-model-calls 12 --out agentcore-report.json
```

AgentCore invocations themselves may be billable even when no model is called. Deploying `RuntimeMode=bedrock` requires explicit allowlists (`ModelIds`, optional `KnowledgeBaseIds`, `GuardrailIds`) and approved inference snapshots; the caller trusts the remote runtime to enforce its configuration. The template uses the default IAM-authorized HTTP runtime and public outbound network mode, not an anonymous public web application. For VPC-only workloads adapt the network configuration. The CloudFormation template has not been deployed.

## 4. KMS evidence signing

Use an existing asymmetric RSA_2048 (or compatible RSA) SIGN_VERIFY key, with permissions scoped to its ARN. Keep signing authorization separate from verification:

```bash
agentdelta sign-report --allow-aws --report aws-report.json \
  --key-id "$SIGNING_KEY_ARN" --region "$AWS_REGION" --out report.sig.json
agentdelta verify-signature --allow-aws --report aws-report.json \
  --signature report.sig.json --key-id "$SIGNING_KEY_ARN" --region "$AWS_REGION"
```

The signer authorizes the report digest; this is not a proof of safety, completeness or execution integrity. Verify against the expected key ARN, not a key chosen by the envelope.

## 5. Cleanup

Delete the stack when finished using `aws cloudformation delete-stack --stack-name agentdelta-sandbox --region "$AWS_REGION"`. Independently clean up only the test resources you created (ECR image, KB/vector storage, log groups, optional keys) after checking dependencies and retention requirements. AWS requests, storage and deployment can incur charges; trial bounds are not a dollar budget.

Reference: [CloudFormation Runtime resource](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-bedrockagentcore-runtime.html).
