"""Prepare or remove a transient NAT gateway for the private collector subnet."""

import os
from datetime import UTC, datetime


def handler(event, context):
    import boto3

    ec2 = boto3.client("ec2")
    subnet = os.environ["SUBNET"]
    route = {"RouteTableId": os.environ["TABLE"], "DestinationCidrBlock": "0.0.0.0/0"}
    allocation = os.environ["ALLOCATION"]
    gateways = ec2.describe_nat_gateways(
        Filter=[
            {"Name": "subnet-id", "Values": [subnet]},
            {"Name": "state", "Values": ["available", "pending"]},
            {"Name": "tag:Service", "Values": ["lawdiff-refresh"]},
        ]
    )["NatGateways"]
    if event["action"] == "close":
        for gateway in gateways:
            ec2.delete_nat_gateway(NatGatewayId=gateway["NatGatewayId"])
        return len(gateways)
    if event["action"] != "open":
        raise ValueError("Invalid network operation")
    if event.get("scheduled") and datetime.now(UTC).hour != 17:
        raise ValueError("Discarding late NAT startup")
    if gateways:
        gateway_id = gateways[0]["NatGatewayId"]
    else:
        gateway_id = ec2.create_nat_gateway(
            SubnetId=subnet,
            AllocationId=allocation,
            TagSpecifications=[
                {
                    "ResourceType": "natgateway",
                    "Tags": [{"Key": "Service", "Value": "lawdiff-refresh"}],
                }
            ],
        )["NatGateway"]["NatGatewayId"]
    ec2.get_waiter("nat_gateway_available").wait(
        NatGatewayIds=[gateway_id], WaiterConfig={"Delay": 10, "MaxAttempts": 42}
    )
    tables = ec2.describe_route_tables(RouteTableIds=[route["RouteTableId"]])
    if any(
        r.get("DestinationCidrBlock") == "0.0.0.0/0"
        for r in tables["RouteTables"][0]["Routes"]
    ):
        ec2.replace_route(**route, NatGatewayId=gateway_id)
    else:
        ec2.create_route(**route, NatGatewayId=gateway_id)
    return gateway_id
