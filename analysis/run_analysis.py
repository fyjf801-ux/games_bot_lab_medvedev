"""Анализ датасета компьютерных игр (NumPy, Pandas, Matplotlib, SciPy)."""

import json
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATASET_PATH = os.path.join(BASE_DIR, "data", "games_dataset.csv")
CHARTS_DIR = os.path.join(BASE_DIR, "analysis", "charts")
SUMMARY_PATH = os.path.join(BASE_DIR, "analysis", "summary_metrics.json")

os.makedirs(CHARTS_DIR, exist_ok=True)

# Единый стиль графиков Matplotlib
plt.rcParams.update({
    "figure.facecolor": "#FFFFFF",
    "axes.facecolor": "#F8FAFC",
    "axes.edgecolor": "#CBD5E1",
    "axes.grid": True,
    "grid.color": "#E2E8F0",
    "grid.linestyle": "--",
    "grid.alpha": 0.7,
    "font.size": 11,
})

NAVY = "#1B365D"
TEAL = "#0F766E"
CYAN = "#0284C7"
AMBER = "#D97706"
CORAL = "#E11D48"


def run() -> dict:
    """Выполнить полный цикл анализа данных: загрузка, очистка, визуализация, гипотезы."""
    # 1. Загрузка сырого датасета
    df_raw = pd.read_csv(DATASET_PATH)
    raw_rows = len(df_raw)
    duplicates_count = int(df_raw.duplicated().sum())
    missing_before = {k: int(v) for k, v in df_raw.isna().sum().items() if v > 0}

    # 2. Подготовка и очистка данных (Pandas + NumPy)
    df = df_raw.drop_duplicates().copy()
    critic_median = float(np.nanmedian(df["critic_score"]))
    playtime_median = float(np.nanmedian(df["avg_playtime_hours"]))
    df["critic_score"] = df["critic_score"].fillna(critic_median)
    df["avg_playtime_hours"] = df["avg_playtime_hours"].fillna(playtime_median)

    # Приводим оценки игроков к 100-балльной шкале для прямого сравнения
    df["user_score_100"] = df["user_score"] * 10.0
    df["score_gap"] = df["user_score_100"] - df["critic_score"]
    df["mode_label"] = np.where(df["is_online"] == 1, "Онлайн-игры", "Одиночные игры")

    clean_rows = len(df)

    # 3. Описательная статистика
    critic_mean = float(np.mean(df["critic_score"]))
    critic_std = float(np.std(df["critic_score"], ddof=1))
    user_mean = float(np.mean(df["user_score"]))
    user_std = float(np.std(df["user_score"], ddof=1))

    # --- График 1: Гистограмма распределения оценок критиков и игроков ---
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4))
    axes[0].hist(df["critic_score"], bins=16, color=NAVY, edgecolor="white", alpha=0.88)
    axes[0].axvline(critic_mean, color=CORAL, linestyle="--", linewidth=2, label=f"Среднее: {critic_mean:.1f}")
    axes[0].set_title("Распределение оценок критиков (Metacritic)", fontweight="bold", color=NAVY)
    axes[0].set_xlabel("Оценка (0–100)")
    axes[0].set_ylabel("Количество игр")
    axes[0].legend()

    axes[1].hist(df["user_score"], bins=16, color=TEAL, edgecolor="white", alpha=0.88)
    axes[1].axvline(user_mean, color=AMBER, linestyle="--", linewidth=2, label=f"Среднее: {user_mean:.2f}")
    axes[1].set_title("Распределение пользовательских оценок", fontweight="bold", color=NAVY)
    axes[1].set_xlabel("Оценка игроков (0–10)")
    axes[1].set_ylabel("Количество игр")
    axes[1].legend()

    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, "01_ratings_distribution.png"), dpi=160)
    plt.close()

    # --- График 2: Столбчатая диаграмма по жанрам (количество и средний рейтинг) ---
    genre_stats = (
        df.groupby("genre")
        .agg(count=("game_id", "count"), avg_critic=("critic_score", "mean"))
        .sort_values("count", ascending=True)
    )
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.8))
    axes[0].barh(genre_stats.index, genre_stats["count"], color=CYAN, alpha=0.9)
    axes[0].set_title("Количество игр по жанрам", fontweight="bold", color=NAVY)
    axes[0].set_xlabel("Число игр в датасете")
    for i, val in enumerate(genre_stats["count"]):
        axes[0].text(val + 0.5, i, str(val), va="center", fontsize=9, fontweight="bold", color=NAVY)

    genre_by_rating = genre_stats.sort_values("avg_critic", ascending=True)
    axes[1].barh(genre_by_rating.index, genre_by_rating["avg_critic"], color=TEAL, alpha=0.9)
    axes[1].set_xlim(65, 92)
    axes[1].set_title("Средняя оценка критиков по жанрам", fontweight="bold", color=NAVY)
    axes[1].set_xlabel("Средний Metacritic")
    for i, val in enumerate(genre_by_rating["avg_critic"]):
        axes[1].text(val + 0.3, i, f"{val:.1f}", va="center", fontsize=9, fontweight="bold", color=NAVY)

    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, "02_genres_top.png"), dpi=160)
    plt.close()

    # --- График 3: Диаграмма рассеивания (корреляция оценок критиков и игроков) ---
    r_pearson, p_pearson = stats.pearsonr(df["critic_score"], df["user_score"])
    slope, intercept = np.polyfit(df["critic_score"], df["user_score"], 1)
    x_line = np.linspace(df["critic_score"].min(), df["critic_score"].max(), 100)

    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    for is_on, col, lbl in [(0, NAVY, "Одиночные игры"), (1, AMBER, "Онлайн-игры")]:
        sub = df[df["is_online"] == is_on]
        ax.scatter(sub["critic_score"], sub["user_score"], c=col, alpha=0.72, s=46, edgecolors="white", linewidth=0.5, label=lbl)
    ax.plot(x_line, slope * x_line + intercept, color=CORAL, linewidth=2.2, label=f"Линия тренда (r = {r_pearson:.3f})")
    ax.set_title("Зависимость пользовательской оценки от оценки критиков", fontweight="bold", color=NAVY)
    ax.set_xlabel("Оценка критиков (Metacritic)")
    ax.set_ylabel("Пользовательская оценка (0–10)")
    ax.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, "03_critic_vs_user_scatter.png"), dpi=160)
    plt.close()

    # --- График 4: Диаграмма размаха (Boxplot) — Онлайн vs Одиночные игры ---
    single_scores = df.loc[df["is_online"] == 0, "user_score"]
    online_scores = df.loc[df["is_online"] == 1, "user_score"]
    t_stat, p_ttest = stats.ttest_ind(single_scores, online_scores, equal_var=False)

    fig, axes = plt.subplots(1, 2, figsize=(10.8, 4.5))
    bp1 = axes[0].boxplot(
        [single_scores, online_scores],
        tick_labels=["Одиночные игры", "Онлайн-игры"],
        patch_artist=True,
        medianprops={"color": CORAL, "linewidth": 2},
    )
    for patch, color in zip(bp1["boxes"], [NAVY, TEAL]):
        patch.set_facecolor(color)
        patch.set_alpha(0.75)
    axes[0].set_title("Оценки игроков: одиночные vs онлайн", fontweight="bold", color=NAVY)
    axes[0].set_ylabel("Оценка игроков (0–10)")

    single_pt = df.loc[df["is_online"] == 0, "avg_playtime_hours"]
    online_pt = df.loc[df["is_online"] == 1, "avg_playtime_hours"]
    bp2 = axes[1].boxplot(
        [single_pt, online_pt],
        tick_labels=["Одиночные игры", "Онлайн-игры"],
        patch_artist=True,
        medianprops={"color": CORAL, "linewidth": 2},
    )
    for patch, color in zip(bp2["boxes"], [CYAN, AMBER]):
        patch.set_facecolor(color)
        patch.set_alpha(0.75)
    axes[1].set_title("Среднее время игры (часов)", fontweight="bold", color=NAVY)
    axes[1].set_ylabel("Часы прохождения / игры")

    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, "04_online_vs_single_boxplot.png"), dpi=160)
    plt.close()

    summary = {
        "raw_rows": raw_rows,
        "clean_rows": clean_rows,
        "duplicates_removed": duplicates_count,
        "missing_before": missing_before,
        "critic_mean": round(critic_mean, 2),
        "critic_std": round(critic_std, 2),
        "critic_median": round(critic_median, 2),
        "user_mean": round(user_mean, 2),
        "user_std": round(user_std, 2),
        "pearson_r": round(float(r_pearson), 4),
        "pearson_p": float(p_pearson),
        "single_user_mean": round(float(single_scores.mean()), 2),
        "online_user_mean": round(float(online_scores.mean()), 2),
        "single_playtime_median": round(float(single_pt.median()), 1),
        "online_playtime_median": round(float(online_pt.median()), 1),
        "ttest_stat": round(float(t_stat), 4),
        "ttest_p": float(p_ttest),
        "top_genre_by_rating": str(genre_by_rating.index[-1]),
        "top_genre_rating": round(float(genre_by_rating["avg_critic"].iloc[-1]), 2),
    }

    with open(SUMMARY_PATH, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print("ANALYSIS SUMMARY:", json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


if __name__ == "__main__":
    run()
