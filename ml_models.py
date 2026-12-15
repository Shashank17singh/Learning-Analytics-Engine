"""
Machine Learning models for assessment analytics.
Provides a unified interface for classification, regression, and clustering.
"""

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
    silhouette_score,
)
from sklearn.model_selection import TimeSeriesSplit, cross_val_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

# Only values known before the current attempt are used for forecasts.
BASE_FEATURES = [
    "previous_percentage",
    "prior_mean",
    "previous_seconds",
    "attempt_number",
]
CLASSIFICATION_FEATURES = BASE_FEATURES.copy()


@dataclass
class ModelResult:
    """Standardized container for machine learning evaluation results."""

    model: Any
    predictions: np.ndarray
    metrics: dict[str, float]
    feature_names: list[str]
    additional_data: dict[str, Any]


class AssessmentAnalyticsModel:
    """
    Facade for all Machine Learning operations on assessment data.
    Provides feature engineering, classification, regression, and clustering capabilities.
    """

    def __init__(self, random_state: int = 42):
        self.random_state = random_state

    def engineer_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Derives velocity and progression metrics from raw assessment attempts."""
        df = df.copy()

        # Calculate speed (score per second)
        df["speed"] = df["score"] / df["time_taken_seconds"].replace(0, 1)

        # Boolean flag for attempts faster than the global median
        median_time = df["time_taken_seconds"].median()
        df["is_fast"] = (df["time_taken_seconds"] < median_time).astype(int)

        # Calculate attempt trajectory
        df["review_ratio"] = df.get("reviews_used", 0) / df.get(
            "total_questions", pd.Series(1, index=df.index)
        ).clip(lower=1)
        df = self._chronological(df)
        df["attempt_number"] = df.groupby("student_name").cumcount() + 1
        df["score_improvement"] = (
            df.groupby("student_name")["score_percentage"].diff().fillna(0)
        )

        return df

    @staticmethod
    def _chronological(df):
        ordered = df.copy()
        ordered["attempt_date"] = pd.to_datetime(
            ordered["attempt_date"], utc=True, errors="coerce", format="mixed"
        )
        keys = ["attempt_date"]
        if "attempt_id" in ordered:
            keys.append("attempt_id")
        return ordered.sort_values(keys, kind="stable")

    def forecast_frame(self, df):
        """One-step-ahead forecasts. Ignore undated and first-ever attempts."""
        frame = self._chronological(df).dropna(
            subset=["attempt_date", "score_percentage", "student_name"]
        )
        students = frame.groupby("student_name", sort=False)
        frame["attempt_number"] = students.cumcount() + 1
        frame["previous_percentage"] = students["score_percentage"].shift(1)
        frame["previous_seconds"] = students["time_taken_seconds"].shift(1)
        frame["prior_mean"] = students["score_percentage"].transform(
            lambda values: values.shift(1).expanding().mean()
        )
        return frame.dropna(subset=BASE_FEATURES).reset_index(drop=True)

    def train_classifiers(self, df: pd.DataFrame) -> dict[str, ModelResult]:
        frame = self.forecast_frame(df)
        if len(frame) < 8:
            return {}
        split = len(frame) * 3 // 4
        X = frame[CLASSIFICATION_FEATURES]
        y = frame["passed"].astype(int)
        X_train, X_test = X.iloc[:split], X.iloc[split:]
        y_train, y_test = y.iloc[:split], y.iloc[split:]
        if y_train.nunique() < 2:
            return {}

        # Never include the final quarter in tuning or fit a scaler across folds.
        folds = [
            (train, val)
            for train, val in TimeSeriesSplit(n_splits=5).split(X_train)
            if y_train.iloc[train].nunique() == 2
        ]
        models = {
            "logistic_regression": make_pipeline(
                StandardScaler(),
                LogisticRegression(random_state=self.random_state, max_iter=1000),
            ),
            "random_forest": RandomForestClassifier(
                n_estimators=100, random_state=self.random_state, max_depth=5
            ),
        }
        results = {}
        for name, model in models.items():
            model.fit(X_train, y_train)
            predicted = model.predict(X_test)
            cv = (
                cross_val_score(model, X_train, y_train, cv=folds, scoring="accuracy")
                if folds
                else np.array([])
            )
            data = {
                "confusion_matrix": confusion_matrix(y_test, predicted, labels=[0, 1]),
                "report": classification_report(
                    y_test, predicted, labels=[0, 1], zero_division=0, output_dict=True
                ),
                "cv_folds": len(cv),
            }
            if name == "random_forest":
                data["feature_importances"] = pd.Series(
                    model.feature_importances_, index=CLASSIFICATION_FEATURES
                ).sort_values(ascending=False)
            results[name] = ModelResult(
                model,
                predicted,
                {
                    "accuracy": accuracy_score(y_test, predicted),
                    "precision": precision_score(y_test, predicted, zero_division=0),
                    "recall": recall_score(y_test, predicted, zero_division=0),
                    "f1": f1_score(y_test, predicted, zero_division=0),
                    "cv_mean": cv.mean() if folds else np.nan,
                    "cv_std": cv.std() if folds else np.nan,
                },
                CLASSIFICATION_FEATURES,
                data,
            )
        return results

    def train_regression(self, df: pd.DataFrame) -> ModelResult | None:
        frame = self.forecast_frame(df)
        if len(frame) < 8:
            return None
        split = len(frame) * 3 // 4
        X = frame[BASE_FEATURES]
        y = frame["score_percentage"]
        model = LinearRegression().fit(X.iloc[:split], y.iloc[:split])
        y_test = y.iloc[split:]
        preds = model.predict(X.iloc[split:]).clip(0, 100)
        mse = mean_squared_error(y_test, preds)
        return ModelResult(
            model,
            preds,
            {
                "mae": mean_absolute_error(y_test, preds),
                "mse": mse,
                "rmse": np.sqrt(mse),
                "r2": r2_score(y_test, preds) if y_test.nunique() > 1 else np.nan,
            },
            BASE_FEATURES,
            {
                "intercept": model.intercept_,
                "coefficients": pd.Series(model.coef_, index=BASE_FEATURES),
                "y_test": y_test,
            },
        )

    def train_clustering(self, df: pd.DataFrame, n_clusters: int = 3) -> dict[str, Any]:
        """Segments learners based on performance and time utilization using K-Means."""
        df = df.copy()
        cluster_features = ["score_percentage", "time_taken_seconds"]
        X = df[cluster_features].fillna(0)

        unique = len(X.drop_duplicates())
        if unique < 2 or len(X) < 3:
            return {}
        n_clusters = min(n_clusters, unique, len(X) - 1)
        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X)

        kmeans = KMeans(
            n_clusters=n_clusters, random_state=self.random_state, n_init=10
        )
        labels = kmeans.fit_predict(X_scaled)
        df["cluster"] = labels

        cluster_summary = (
            df.groupby("cluster")
            .agg(
                avg_score=("score_percentage", "mean"),
                avg_time=("time_taken_seconds", "mean"),
                count=("cluster", "size"),
            )
            .sort_values("avg_score", ascending=False)
        )

        # Assign semantic labels based on score performance
        cluster_names = {
            idx: f"Group {rank + 1}" for rank, idx in enumerate(cluster_summary.index)
        }
        cluster_summary["segment"] = cluster_summary.index.map(cluster_names)
        df["segment"] = df["cluster"].map(cluster_names)
        k_values = list(range(1, min(8, unique) + 1))
        inertias = [
            kmeans.inertia_
            if k == n_clusters
            else KMeans(n_clusters=k, random_state=self.random_state, n_init=5)
            .fit(X_scaled)
            .inertia_
            for k in k_values
        ]
        sil_score = silhouette_score(X_scaled, labels) if n_clusters > 1 else 0.0

        return {
            "model": kmeans,
            "labels": labels,
            "df_clustered": df,
            "elbow_data": {"k_range": k_values, "inertias": inertias},
            "cluster_summary": cluster_summary,
            "metrics": {
                "silhouette_score": sil_score,
                "inertia": kmeans.inertia_,
            },
            "feature_names": cluster_features,
        }
