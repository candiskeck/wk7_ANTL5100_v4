import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from dash import Dash, dcc, html, Input, Output

# ---------- LOAD DATA ----------
strikes = pd.read_csv(
    r"C:\Users\Candis\Documents\candis\ANTL 5100\Strike_Reports.csv",
    encoding='latin1',
    low_memory=False
)
airports = pd.read_csv(r"C:\Users\Candis\Documents\candis\ANTL 5100\Airports_USA.csv")

strikes.columns = strikes.columns.str.upper().str.strip()
airports.columns = airports.columns.str.upper().str.strip()

# ---------- Merge Data ----------
merged = strikes.merge(
    airports,
    left_on="AIRPORT_ID",
    right_on="IDENT",
    how="left"
)

# ---------- Fallback for missing coordinates ----------
missing = merged[merged["LATITUDE_DEG"].isna()]
if not missing.empty:
    fallback = missing.merge(
        airports,
        left_on="AIRPORT",
        right_on="IATA_CODE",
        how="left",
        suffixes=("", "_FB")
    )
    for col in ["LATITUDE_DEG", "LONGITUDE_DEG"]:
        merged.loc[merged[col].isna(), col] = fallback[col + "_FB"].values

merged["LATITUDE_DEG"] = pd.to_numeric(merged["LATITUDE_DEG"], errors="coerce")
merged["LONGITUDE_DEG"] = pd.to_numeric(merged["LONGITUDE_DEG"], errors="coerce")
merged["INCIDENT_DATE"] = pd.to_datetime(merged["INCIDENT_DATE"])

# ---------- Aggregate ----------
airport_summary = (
    merged.groupby(["AIRPORT_ID", "AIRPORT", "LATITUDE_DEG", "LONGITUDE_DEG"])
    .agg(
        TOTAL_STRIKES=("INDEX_NR", "count"),
        DAMAGE_STRIKES=("INDICATED_DAMAGE", lambda x: sum(x == "Y")),
        ENGINE_STRIKES=("STR_ENG1", "sum"),
        AVG_COST=("COST_REPAIRS", "mean")
    )
    .reset_index()
)

# ---------- Custom Risk Score ----------
airport_summary["RISK_SCORE"] = (
        airport_summary["TOTAL_STRIKES"]
        + 2 * airport_summary["DAMAGE_STRIKES"]
        + 3 * airport_summary["ENGINE_STRIKES"]
        + 0.0001 * airport_summary["AVG_COST"].fillna(0)
)

# ---------- Drop airports with missing coordinates for map ----------
airport_summary_map = airport_summary.dropna(subset=["LATITUDE_DEG", "LONGITUDE_DEG"])

# ---------- DASH APP ----------
app = Dash(__name__)

# ---------- Layout ----------
app.layout = html.Div([
    html.H1("FAA Bird Strike Dashboard", style={"textAlign": "center"}),

    html.Div([
        dcc.Graph(id="airport-map")
    ], style={"width": "60%", "display": "inline-block", "verticalAlign": "top"}),

    html.Div([
        html.Label("Select Airports to Compare:"),
        dcc.Dropdown(
            id="airport-dropdown",
            options=[{"label": row["AIRPORT"], "value": row["AIRPORT_ID"]}
                     for _, row in airport_summary.iterrows()],
            value=[airport_summary["AIRPORT_ID"].iloc[0]],  # default selection
            multi=True
        ),
        dcc.Graph(id="time-series")
    ], style={"width": "38%", "display": "inline-block", "verticalAlign": "top", "paddingLeft": "2%"})
])


# ---------- Callback: Update time series ----------
@app.callback(
    Output("time-series", "figure"),
    Input("airport-dropdown", "value")
)
def update_time_series(selected_airports):
    fig = go.Figure()  # use go.Figure instead of px.line

    if not selected_airports:
        return fig

    for airport_id in selected_airports:
        subset = merged[merged["AIRPORT_ID"] == airport_id]
        if not subset.empty:
            # Aggregate by date
            ts = subset.groupby("INCIDENT_DATE").size().reset_index(name="COUNT")
            ts = ts.sort_values("INCIDENT_DATE")  # important!

            # Add line trace
            fig.add_trace(go.Scatter(
                x=ts["INCIDENT_DATE"],
                y=ts["COUNT"],
                mode="lines+markers",
                name=subset["AIRPORT"].iloc[0]
            ))

    fig.update_layout(
        title="Bird Strikes Over Time",
        xaxis_title="Date",
        yaxis_title="Number of Bird Strikes",
        height=500
    )
    return fig


# ---------- Callback: Initialize map ----------
@app.callback(
    Output("airport-map", "figure"),
    Input("airport-map", "id")  # dummy input for initial load
)
def initialize_map(_):
    fig = px.scatter_geo(
        airport_summary_map,
        lat="LATITUDE_DEG",
        lon="LONGITUDE_DEG",
        size="TOTAL_STRIKES",
        color="RISK_SCORE",
        hover_name="AIRPORT",
        hover_data=["AIRPORT_ID", "TOTAL_STRIKES", "RISK_SCORE"],
        color_continuous_scale="Reds",
        scope="usa",
        title="FAA Airport Bird Strike Risk Score"
    )
    fig.update_traces(customdata=airport_summary_map[["AIRPORT_ID"]])
    fig.update_layout(height=600, margin={"r": 0, "t": 50, "l": 0, "b": 0})
    return fig


# ---------- Callback: Map click replaces dropdown selection ----------
@app.callback(
    Output("airport-dropdown", "value"),
    Input("airport-map", "clickData")
)
def map_click_to_dropdown(clickData):
    if clickData is None:
        return [airport_summary["AIRPORT_ID"].iloc[0]]  # default
    clicked_airport = clickData["points"][0]["customdata"][0]
    return [clicked_airport]  # replaces selection


# ---------- Run Server ----------
if __name__ == "__main__":
    app.run(debug=True)
