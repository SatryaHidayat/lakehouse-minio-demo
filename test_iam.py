import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

s3_bi = boto3.client(
    "s3",
    endpoint_url="http://localhost:9000",
    aws_access_key_id="bi_analyst",
    aws_secret_access_key="analyst123",
    config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    region_name="us-east-1",
)

# 1. Harus BERHASIL (list + read di gold-retail)
gold_objs = s3_bi.list_objects_v2(Bucket="gold-retail").get("Contents", [])
print("Gold list:", [o["Key"] for o in gold_objs])
data = s3_bi.get_object(Bucket="gold-retail", Key="analytics/monthly_order_status.parquet")
print("Gold read:", len(data["Body"].read()), "bytes")

# 2. Harus DITOLAK (AccessDenied)
for b in ["bronze-retail", "silver-retail"]:
    try:
        s3_bi.list_objects_v2(Bucket=b)
        print(f"{b}: MASIH BISA DIAKSES")
    except ClientError as e:
        print(f"{b}: DITOLAK -> {e.response['Error']['Code']}")