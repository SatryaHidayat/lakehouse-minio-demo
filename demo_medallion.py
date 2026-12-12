import io
import os
import boto3
from botocore.client import Config
import pandas as pd

# 1. Koneksi ke MinIO via Amazon S3 API
s3 = boto3.client(
    "s3",
    endpoint_url="http://localhost:9000",
    aws_access_key_id="adminlakehouse",
    aws_secret_access_key="password123",
    config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    region_name="us-east-1",
)

# 2. Membuat 3 Bucket Medallion Architecture
buckets = ["bronze-retail", "silver-retail", "gold-retail"]
existing = [b["Name"] for b in s3.list_buckets()["Buckets"]]
for b in buckets:
    if b not in existing:
        s3.create_bucket(Bucket=b)
        print(f"[INFO] Bucket '{b}' berhasil dibuat.")

# ==========================================
# TAHAP 1: BRONZE LAYER (Raw CSV)
# ==========================================
local_csv = "dataset/olist_orders_dataset.csv"
bronze_key = "ecommerce/olist_orders_dataset.csv"
bronze_size = os.path.getsize(local_csv)

s3.upload_file(local_csv, "bronze-retail", bronze_key)
print(f"[BRONZE] Uploaded {bronze_key} ({bronze_size / (1024*1024):.2f} MB)")

# ==========================================
# TAHAP 2: SILVER LAYER (Cleaned & Partitioned Parquet)
# ==========================================
obj = s3.get_object(Bucket="bronze-retail", Key=bronze_key)
df = pd.read_csv(io.BytesIO(obj["Body"].read()))

df = df.dropna(subset=["order_purchase_timestamp"]).copy()
df["order_purchase_timestamp"] = pd.to_datetime(df["order_purchase_timestamp"])
df["year"] = df["order_purchase_timestamp"].dt.year
df["month"] = df["order_purchase_timestamp"].dt.month.astype(str).str.zfill(2)

silver_size = 0
for (year, month), group in df.groupby(["year", "month"]):
    buf = io.BytesIO()
    group.drop(columns=["year", "month"]).to_parquet(
        buf, index=False, compression="snappy"
    )
    data_bytes = buf.getvalue()
    silver_size += len(data_bytes)

    key = f"orders/year={year}/month={month}/part-0001.parquet"
    s3.put_object(Bucket="silver-retail", Key=key, Body=data_bytes)

print(
    f"[SILVER] Tersimpan terpartisi ke 'silver-retail' ({silver_size / (1024*1024):.2f} MB)"
)

# ==========================================
# TAHAP 3: GOLD LAYER (Monthly Order Summary)
# ==========================================
df_gold = (
    df.groupby(["year", "month", "order_status"], as_index=False)
    .agg(total_orders=("order_id", "count"))
    .sort_values(["year", "month", "total_orders"], ascending=[True, True, False])
)

gold_buf = io.BytesIO()
df_gold.to_parquet(gold_buf, index=False, compression="snappy")
gold_bytes = gold_buf.getvalue()
s3.put_object(
    Bucket="gold-retail",
    Key="analytics/monthly_order_status.parquet",
    Body=gold_bytes,
)
print(
    f"[GOLD] Agregasi analitik tersimpan ke 'gold-retail' ({len(gold_bytes) / 1024:.2f} KB)"
)

# ==========================================
# RINGKASAN UNTUK TABEL 4.1 DI LAPORAN
# ==========================================
saving_pct = (1 - (silver_size / bronze_size)) * 100
print("\n==========================================")
print("RINGKASAN EFISIENSI STORAGE")
print("==========================================")
print(f"Ukuran Raw CSV (Bronze) : {bronze_size / (1024*1024):.2f} MB")
print(f"Ukuran Parquet (Silver) : {silver_size / (1024*1024):.2f} MB")
print(f"Ukuran Agregasi (Gold)  : {len(gold_bytes) / 1024:.2f} KB")
print(f"Penghematan Kapasitas   : {saving_pct:.2f}%")