import io
import boto3
from botocore.client import Config
from botocore.exceptions import ClientError
import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="Lakehouse Gold Dashboard", layout="wide")
st.title("Dashboard Analitik Gold Layer — Olist E-Commerce")
st.caption("Sumber: bucket `gold-retail` (akses read-only `bi_analyst`)")

s3 = boto3.client(
    "s3",
    endpoint_url="http://localhost:9000",
    aws_access_key_id="bi_analyst",
    aws_secret_access_key="analyst123",
    config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    region_name="us-east-1",
)

obj = s3.get_object(
    Bucket="gold-retail", Key="analytics/monthly_order_status.parquet"
)
df = pd.read_parquet(io.BytesIO(obj["Body"].read()))
df["periode"] = (
    df["year"].astype(str) + "-" + df["month"].astype(str).str.zfill(2)
)

# Filter status pesanan di sidebar
all_status = sorted(df["order_status"].unique().tolist())
selected_status = st.sidebar.multiselect(
    "Filter Status Pesanan", all_status, default=all_status
)
filtered = df[df["order_status"].isin(selected_status)]

# KPI ringkas
col1, col2, col3 = st.columns(3)
col1.metric("Total Pesanan", f"{int(filtered['total_orders'].sum()):,}")
col2.metric("Jumlah Bulan", filtered["periode"].nunique())
col3.metric("Status Terpilih", len(selected_status))

# Grafik tren bulanan
monthly = filtered.groupby("periode", as_index=False)["total_orders"].sum()
fig_line = px.line(
    monthly,
    x="periode",
    y="total_orders",
    markers=True,
    title="Tren Jumlah Pesanan per Bulan",
)
st.plotly_chart(fig_line, width="stretch")

# Grafik breakdown per status
by_status = (
    filtered.groupby("order_status", as_index=False)["total_orders"]
    .sum()
    .sort_values("total_orders", ascending=False)
)
fig_bar = px.bar(
    by_status,
    x="order_status",
    y="total_orders",
    title="Total Pesanan per Status",
)
st.plotly_chart(fig_bar, width="stretch")

# Tabel hasil agregasi
st.subheader("Data Agregasi (Gold Layer)")
st.dataframe(
    filtered[["periode", "order_status", "total_orders"]],
    width="stretch",
    hide_index=True,
)

# Bukti isolasi akses IAM di sidebar
st.sidebar.divider()
st.sidebar.subheader("Uji Akses IAM (`bi_analyst`)")
for b in ["gold-retail", "bronze-retail", "silver-retail"]:
    try:
        s3.list_objects_v2(Bucket=b, MaxKeys=1)
        st.sidebar.success(f"{b}: Diizinkan")
    except ClientError as e:
        st.sidebar.error(f"{b}: Ditolak ({e.response['Error']['Code']})")