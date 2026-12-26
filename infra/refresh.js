// Separate stack. No MCP or public function URL is attached to the collector.
const cdk = require("aws-cdk-lib");
const { aws_iam: iam, aws_lambda: lambda, aws_events: events,
  aws_events_targets: targets, aws_logs: logs, aws_cloudwatch: cw } = cdk;
const fs = require("node:fs");
const path = require("node:path");
const os = require("node:os");
const app = new cdk.App();
const stack = new cdk.Stack(app, "LawDiffRefresh", {
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: "ap-northeast-2" },
});
const bucket = cdk.aws_s3.Bucket.fromBucketName(stack, "Editions",
  new cdk.CfnParameter(stack, "EditionBucket", { type: "String" }).valueAsString);
const enabled = app.node.tryGetContext("scheduled") === "true";
const work = fs.mkdtempSync(path.join(os.tmpdir(),"lawdiff-refresh-"));
fs.mkdirSync(path.join(work, "national"));
for (const file of ["__init__", "refresh_handler", "refresh", "edition", "portable",
    "build", "relations", "collect", "sync", "retired"]) {
  fs.copyFileSync(path.join(__dirname,"../national",file+".py"),path.join(work,"national",file+".py"));
}
const common = {
  runtime: lambda.Runtime.PYTHON_3_12, retryAttempts: 0,
  maxEventAge: cdk.Duration.minutes(5), reservedConcurrentExecutions: 1,
};
const collector = new lambda.Function(stack, "Refresh", {
  ...common, functionName: "lawdiff-refresh", code: lambda.Code.fromAsset(work),
  handler: "national.refresh_handler.handler", memorySize: 3072,
  timeout: cdk.Duration.minutes(15), ephemeralStorageSize: cdk.Size.gibibytes(3),
  logGroup: new logs.LogGroup(stack, "RunLogs", { retention: logs.RetentionDays.THREE_MONTHS }),
  environment: { LAW_EDITION_BUCKET: bucket.bucketName },
});
collector.addToRolePolicy(new iam.PolicyStatement({
  actions: ["ssm:GetParameter"],
  resources: [stack.formatArn({ service:"ssm", resource:"parameter", resourceName:"lawdiff/refresh/oc" })],
}));
collector.addToRolePolicy(new iam.PolicyStatement({
  actions: ["s3:GetObject","s3:PutObject","s3:AbortMultipartUpload"],
  resources: ["current.json","editions/*","inventories/*"].map(key => bucket.arnForObjects(key)),
}));
// EventBridge cron uses UTC. 18:00 UTC is 03:00 the following day in Seoul.
new events.Rule(stack, "Daily", {
  enabled, schedule: events.Schedule.cron({hour:"18", minute:"0"}),
  targets: [new targets.LambdaFunction(collector, {
    event: events.RuleTargetInput.fromObject({action:"refresh"}),
    maxEventAge:cdk.Duration.minutes(4),retryAttempts:1,
  })],
});
const alerts = new cdk.aws_sns.Topic(stack, "Alerts");
const alarm = new cw.Alarm(stack, "RefreshFailed", {
  metric:collector.metricErrors({period:cdk.Duration.minutes(5)}),
  threshold:1, comparisonOperator:cw.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
  evaluationPeriods:1,treatMissingData:cw.TreatMissingData.NOT_BREACHING,
});
alarm.addAlarmAction(new cdk.aws_cloudwatch_actions.SnsAction(alerts));
new cdk.CfnOutput(stack,"AlertTopic",{value:alerts.topicArn});
app.synth();
fs.rmSync(work,{recursive:true});
