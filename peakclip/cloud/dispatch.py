import os
from time import time
from typing import Any

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from ..models import JobStatus
from .catalog import ACTIVE
from .telemetry import log, metric


def dispatch(table: Any, queue: Any, url: str, now: int) -> int:
    entries = table.query(IndexName="jobs", KeyConditionExpression=Key("jobPk").eq(ACTIVE)
                          & Key("jobSk").lte(f"{now:012}~"), Limit=100)["Items"]
    sent = 0
    for row in entries:
        status = row["status"]
        if status in {JobStatus.PROCESSING, JobStatus.UPLOADING} and row.get("lease", 0) > now:
            continue
        clip_id = row["pk"].removeprefix("CLIP#")
        queue.send_message(QueueUrl=url, MessageBody=clip_id)
        try:
            table.update_item(
                Key={"pk": row["pk"], "sk": row["sk"]},
                UpdateExpression="SET #status = :queued, due = :next, jobSk = :order",
                ConditionExpression="#status = :status AND jobSk = :prior",
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues={":queued": JobStatus.QUEUED, ":status": status,
                                           ":next": now + 180, ":order": f"{now+180:012}#{clip_id}",
                                           ":prior": row["jobSk"]},
            )
        except ClientError as error:
            if error.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
        sent += 1
        log("clip_dispatched", clipId=clip_id, jobId=clip_id)
    metric("Dispatcher", JobsDispatched=sent)
    return sent


def handler(event: dict[str, Any], context: Any) -> dict[str, int]:
    from .resources import client, table

    return {"sent": dispatch(table("CATALOG_TABLE"), client("sqs"), os.environ["JOBS_QUEUE"], int(time()))}
