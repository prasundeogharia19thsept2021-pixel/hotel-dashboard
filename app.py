import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="Hotel Bookings Dashboard", layout="wide")

MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]
LEAD_LABELS = ["0-7 days", "8-30", "31-90", "91-180", "181-365", "365+"]
COLORS = {"Completed": "#2b4a7d", "Cancelled": "#c4473a"}


@st.cache_data
def load_data():
    df = pd.read_csv("hotel_bookings.csv")

    # Dates and stay length
    df["month_num"] = df["arrival_date_month"].map({m: i + 1 for i, m in enumerate(MONTHS)})
    df["arrival_date"] = pd.to_datetime(dict(
        year=df["arrival_date_year"],
        month=df["month_num"],
        day=df["arrival_date_day_of_month"],
    ))
    df["nights"] = df["stays_in_weekend_nights"] + df["stays_in_week_nights"]

    # Cleaning
    df["country"] = df["country"].fillna("Unknown")
    df["status"] = df["is_canceled"].map({0: "Completed", 1: "Cancelled"})

    # Revenue only counts completed stays with a sensible daily rate
    valid = (df["is_canceled"] == 0) & (df["nights"] > 0) & df["adr"].between(0, 1000)
    df["revenue"] = (df["adr"] * df["nights"]).where(valid, 0)
    df["valid_nights"] = df["nights"].where(valid, 0)

    df["lead_bin"] = pd.cut(df["lead_time"], [-1, 7, 30, 90, 180, 365, 10000],
                            labels=LEAD_LABELS)
    return df


df = load_data()

# ---------------------------------------------------------------- Sidebar
st.sidebar.header("Filters")
hotels = st.sidebar.multiselect("Hotel", sorted(df["hotel"].unique()),
                                default=sorted(df["hotel"].unique()))
years = st.sidebar.multiselect("Arrival year", sorted(df["arrival_date_year"].unique()),
                               default=sorted(df["arrival_date_year"].unique()))

data = df[df["hotel"].isin(hotels) & df["arrival_date_year"].isin(years)]

st.title("Hotel bookings: demand, cancellations and pricing")
st.caption("Bookings at a city hotel and a resort hotel in Portugal, "
           "arrivals July 2015 to August 2017.")

if data.empty:
    st.warning("No bookings match these filters. Select at least one hotel and one year.")
    st.stop()

# ---------------------------------------------------------------- KPIs
total = len(data)
cancel_rate = data["is_canceled"].mean()
adr = data["revenue"].sum() / max(data["valid_nights"].sum(), 1)

k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("Bookings", f"{total:,}")
k2.metric("Cancellation rate", f"{cancel_rate:.1%}")
k3.metric("Average daily rate", f"€{adr:,.0f}")
k4.metric("Estimated revenue", f"€{data['revenue'].sum() / 1e6:.1f}M")
k5.metric("Average lead time", f"{data['lead_time'].mean():.0f} days")
k6.metric("Average stay", f"{data['nights'].mean():.1f} nights")

# ---------------------------------------------------------------- Timeline
monthly = (data.groupby([pd.Grouper(key="arrival_date", freq="MS"), "status"])
           .size().reset_index(name="bookings"))
fig = px.bar(monthly, x="arrival_date", y="bookings", color="status",
             color_discrete_map=COLORS,
             title="Bookings by arrival month",
             labels={"arrival_date": "Arrival month", "bookings": "Bookings", "status": ""})
st.plotly_chart(fig, use_container_width=True)

# ---------------------------------------------------------------- Row 2
left, right = st.columns(2)

season = data.groupby(["hotel", "month_num"]).agg(
    revenue=("revenue", "sum"), nights=("valid_nights", "sum")).reset_index()
season["adr"] = season["revenue"] / season["nights"]
season["month"] = season["month_num"].apply(lambda m: MONTHS[m - 1][:3])
fig = px.line(season, x="month", y="adr", color="hotel", markers=True,
              title="Average daily rate by month of year",
              labels={"month": "", "adr": "€ per night", "hotel": ""},
              color_discrete_sequence=["#2b4a7d", "#d98e1f"])
left.plotly_chart(fig, use_container_width=True)

top = (data[data["country"] != "Unknown"].groupby(["country", "status"]).size()
       .reset_index(name="bookings"))
top10 = (top.groupby("country")["bookings"].sum().nlargest(10).index)
top = top[top["country"].isin(top10)]
order = top.groupby("country")["bookings"].sum().sort_values().index
fig = px.bar(top, y="country", x="bookings", color="status", orientation="h",
             color_discrete_map=COLORS, title="Top 10 guest countries (country code)",
             category_orders={"country": list(order)},
             labels={"country": "", "bookings": "Bookings", "status": ""})
right.plotly_chart(fig, use_container_width=True)


# ---------------------------------------------------------------- Row 3
def cancel_rate_chart(column, title, order=None, horizontal=False):
    g = data.groupby(column, observed=True)["is_canceled"].agg(["mean", "size"]).reset_index()
    g = g[g["size"] >= 200]                      # skip tiny groups
    g["rate"] = g["mean"] * 100
    kwargs = dict(x="rate", y=column) if horizontal else dict(x=column, y="rate")
    fig = px.bar(g, title=title, hover_data={"size": True, "rate": ":.1f"},
                 color_discrete_sequence=["#c4473a"],
                 labels={"rate": "% cancelled", "size": "Bookings", column: ""},
                 category_orders={column: order} if order else None, **kwargs)
    fig.update_layout(yaxis_range=[0, 100] if not horizontal else None,
                      xaxis_range=[0, 100] if horizontal else None)
    return fig


c1, c2, c3 = st.columns(3)
c1.plotly_chart(cancel_rate_chart("market_segment", "Cancellation rate by market segment",
                                  horizontal=True), use_container_width=True)
c2.plotly_chart(cancel_rate_chart("lead_bin", "Cancellation rate by lead time",
                                  order=LEAD_LABELS), use_container_width=True)
c3.plotly_chart(cancel_rate_chart("deposit_type", "Cancellation rate by deposit type"),
                use_container_width=True)

st.caption("Revenue and ADR use completed stays with at least one night and an ADR between "
           "€0 and €1,000. Revenue is estimated as ADR × nights stayed.")
