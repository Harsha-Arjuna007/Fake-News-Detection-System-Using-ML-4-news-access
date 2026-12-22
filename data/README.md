# Dataset Directory

No fake or synthetic datasets are bundled inside this repository.
To train the Machine Learning classifiers and generate genuine accuracy comparisons in
`models/metrics.json`, place a real labeled dataset here:

## Option 1: ISOT Fake and Real News Dataset (Recommended)
1. Download `Fake.csv` and `True.csv` from the ISOT Research Lab / Kaggle ("Fake and Real News Dataset").
2. Place both files inside this `data/` folder:
   - `data/Fake.csv`
   - `data/True.csv`
3. Run:
   ```bash
   python train_model.py --isot data/
   ```

## Option 2: Any Single Labeled CSV Dataset
Your CSV should include:
- A text column: `text`, `content`, `article`, `news`, `body`, or `title`/`headline`
- A label column: `label`, `target`, `class`, `verdict`, or `is_real` (values: `0`/`1`, `FAKE`/`REAL`, `FALSE`/`TRUE`)

Run:
```bash
python train_model.py --csv data/your_dataset.csv
```

After training completes:
- `models/best_model.joblib` stores the best scikit-learn TF-IDF + classifier pipeline (selected by F1 score).
- `models/metrics.json` stores genuine hold-out test accuracy, precision, recall, F1, ROC-AUC, and confusion matrix values.
- Refresh `/project` or `/admin` (or click **Reload Model from Disk** inside the Admin Dashboard).
