// Separate stack. No MCP or public function URL is attached to the collector.
const cdk = require("aws-cdk-lib");
const { aws_ec2: ec2, aws_iam: iam, aws_lambda: lambda, aws_events: events,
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
const vpc = new ec2.Vpc(stack, "CollectorNetwork", {
  maxAzs: 1, natGateways: 0, restrictDefaultSecurityGroup: false,
  subnetConfiguration: [
    { name: "Gateway", subnetType: ec2.SubnetType.PUBLIC, mapPublicIpOnLaunch: false },
    { name: "Collector", subnetType: ec2.SubnetType.PRIVATE_ISOLATED },
  ],
});
const subnet = vpc.publicSubnets[0];
const table = vpc.isolatedSubnets[0].routeTable.routeTableId;
const ip = new ec2.CfnEIP(stack, "SourceAddress", { domain: "vpc" });
vpc.addGatewayEndpoint("Storage", {
  service: ec2.GatewayVpcEndpointAwsService.S3,
  subnets: [{ subnetType: ec2.SubnetType.PRIVATE_ISOLATED }],
});
const work = fs.mkdtempSync(path.join(os.tmpdir(),"lawdiff-refresh-"));
fs.mkdirSync(path.join(work, "national"));
for (const file of ["__init__", "refresh_handler", "refresh", "edition", "portable",
    "build", "relations", "collect", "sync"]) {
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
  vpc, vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_ISOLATED },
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
const controller = new lambda.Function(stack, "Egress", {
  ...common, functionName: "lawdiff-refresh-egress",
  code: lambda.Code.fromAsset(path.join(__dirname,"egress"), { exclude:["__pycache__"] }),
  handler: "controller.handler", timeout: cdk.Duration.minutes(8),
  logGroup: new logs.LogGroup(stack, "NetworkLogs", { retention: logs.RetentionDays.ONE_MONTH }),
  environment: { SUBNET: subnet.subnetId, TABLE: table, ALLOCATION: ip.attrAllocationId },
});
const arn = (resource,resourceName) => stack.formatArn({service:"ec2",resource,resourceName});
function permit(actions,resources,conditions) {
  controller.addToRolePolicy(new iam.PolicyStatement({actions,resources,conditions}));
}
permit(["ec2:DescribeNatGateways","ec2:DescribeRouteTables"],["*"]);
permit(["ec2:CreateNatGateway"],[arn("subnet",subnet.subnetId),arn("elastic-ip",ip.attrAllocationId),
  arn("vpc",vpc.vpcId),arn("natgateway","*")]);
permit(["ec2:CreateTags"],[arn("natgateway","*")],{StringEquals:{"ec2:CreateAction":"CreateNatGateway"}});
permit(["ec2:DeleteNatGateway"],[arn("natgateway","*")],{StringEquals:{"ec2:ResourceTag/Service":"lawdiff-refresh"}});
permit(["ec2:CreateRoute","ec2:ReplaceRoute"],[arn("route-table",table),arn("natgateway","*")]);
function schedule(id, hour, minute, fn, action) {
  new events.Rule(stack, id, {
    enabled, schedule: events.Schedule.cron({hour, minute}),
    targets: [new targets.LambdaFunction(fn, {
      event: events.RuleTargetInput.fromObject({action, scheduled:true}),
      maxEventAge:cdk.Duration.minutes(4),retryAttempts:1,
    })],
  });
}
// UTC. Startup 02:50 KST, refresh 03:00. Hourly cleanup retries after 03:25.
schedule("Open", "17", "50", controller, "open");
schedule("Daily", "18", "0", collector, "refresh");
schedule("Close", "*", "25", controller, "close");
const alerts = new cdk.aws_sns.Topic(stack, "Alerts");
for (const [id,fn] of [["Refresh",collector],["Network",controller]]) {
  const alarm = new cw.Alarm(stack, id+"Failed", {
    metric:fn.metricErrors({period:cdk.Duration.minutes(5)}),
    threshold:1, comparisonOperator:cw.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
    evaluationPeriods:1,treatMissingData:cw.TreatMissingData.NOT_BREACHING,
  });
  alarm.addAlarmAction(new cdk.aws_cloudwatch_actions.SnsAction(alerts));
}
new cdk.CfnOutput(stack,"AlertTopic",{value:alerts.topicArn});
new cdk.CfnOutput(stack,"LawApiSourceIp",{value:ip.ref});
app.synth();
fs.rmSync(work,{recursive:true});
