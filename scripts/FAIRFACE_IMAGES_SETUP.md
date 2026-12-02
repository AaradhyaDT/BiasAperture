# FairFace Validation Images Setup Guide

## Status: AUTOMATED FETCH + CANONICAL INFERENCE COMPLETE

For most workflows, you **do not** need to download FairFace manually: `bias-aperture direct-audit` (via `src/bias_aperture/dataset_fetcher.py`) automatically fetches stratified FairFace validation images without sign-in, and all five canonical prediction CSVs are already committed under `data/processed/`. Use the manual instructions below only when provisioning the complete local 10,954-image split offline.

**Verified evidence**:

- `10954/10954 images processed` across 5 canonical checkpoints
- `data/processed/fairface_predictions_val.csv` (`ResNet-34` baseline), `fairface_predictions_resnet50_val.csv`, `fairface_predictions_mobilenet_val.csv` (`ViT-B/16 gc-1`), `fairface_predictions_vit_val.csv` (`ViT-B/16 gc-2`), `fairface_predictions_siglip_val.csv`
- Canonical compliance dossiers generated under `report/audit_report_val_*_race.{html,pdf}`

## Option 0: Automatic Stratified Fetch (Recommended)

```bash
uv run --extra direct bias-aperture direct-audit --model-id crangana/trained-gender --sample-size 700
```

## Option 1: Manual Download (Full Local Split)

### Step 1: Download the ZIP from Google Drive

- **URL**: https://drive.google.com/file/d/1Z1RqRo0_JiavaZw2yzZG6WETdZQ8qX86/view
- **File**: `fairface_val_padding0.25.zip` (contains face_images/val/ with 10,954 JPEGs)
- **Size**: ~2 GB
- **Time**: Depends on connection (typically 5-15 minutes on broadband)

### Step 2: Extract to FairFace Directory

```powershell
# After download completes:
cd "path\to\FairFace"
Expand-Archive -Path "fairface_val_padding0.25.zip" -DestinationPath "."
# This creates: data/fairface-img-margin025-trainval/face_images/val/ (or faces/val)
```

### Step 3: Verify Structure

```powershell
# Count images
(Get-ChildItem 'data/fairface-img-margin025-trainval/faces/val' -Recurse -Filter "*.jpg" | Measure-Object).Count
# Should return: 10954
```

---

## Option 2: Direct Download with PowerShell (If Manual Download Fails)

```powershell
# Run from the BiasAperture repository root
$GoogleDriveFileId = "1Z1RqRo0_JiavaZw2yzZG6WETdZQ8qX86"
$OutputZip = "fairface_val_padding0.25.zip"

# Google Drive often throttles direct curl downloads for large archives;
# use a browser download (Option 1) or Option 0 (bias-aperture direct-audit).
```

---

## Option 3: Alternative Images Source (Padding=1.25)

If padding=0.25 is unavailable, you can use the alternative with more margin:

- **URL**: https://drive.google.com/file/d/1g7qNOZz9wC7OfOhcPqH1EZ5bk1UFGmlL/view
- **File**: `fairface_val_padding1.25.zip`
- **Size**: ~2.5 GB (slightly larger, more border around faces)
- **Same structure**: Contains 10,954 validation JPEGs

---

## Expected Directory Structure After Setup

```
FairFace/
├── data/
│   ├── fairface_label_val.csv        Downloaded
│   ├── fairface_label_train.csv      Downloaded
│   └── test_*.csv (test samples)
├── faces/                           (or face_images/)
│   └── val/                         ⏳ TO BE DOWNLOADED
│       ├── 0001.jpg
│       ├── 0002.jpg
│       └── ... (10,954 total)
├── predict.py                        Present
├── predict_bbox.py
├── README.md
└── ...other files...
```

---

## Next Steps (After Images Downloaded)

### 1. Verify Image Count

```powershell
# Run from the repository root
(Get-ChildItem 'data/fairface-img-margin025-trainval/faces/val' -Recurse -Filter "*.jpg" | Measure-Object).Count
# Should return: 10954
```

### 2. Run Inference Pipeline

```powershell
uv run python scripts/run_fairface_inference.py --fairface-root data/fairface-img-margin025-trainval
```

### 3. Verify Output

```powershell
ls data/processed/fairface_predictions_val.csv
# Should contain: 10,954 rows + header
```

---

## Troubleshooting

### Issue: "Cannot find folder 'faces/val'"

**Solution**: After extraction, verify the exact path:

```powershell
Get-ChildItem 'FairFace' -Recurse -Directory -Filter "val" | Format-Table FullName
# Copy the full path and use it in inference script
```

### Issue: "File structure doesn't match"

**Solution**: The extract may create intermediate folders. Ensure your directory structure matches:

- `data/fairface-img-margin025-trainval/faces/val/*.jpg` (10,954 files)
  OR
- `data/fairface-img-margin025-trainval/face_images/val/*.jpg` (10,954 files)

If it's the second, update the inference script path accordingly.

### Issue: Google Drive says "too many downloads"

**Solution**:

- Wait a few minutes and retry
- Use Option 3 (alternative padding source)
- Contact Aaradhya for alternate download link

---

## References

- **FairFace Data**: https://github.com/dchen236/FairFace#data
- **BiasAperture P1.1 Task**: Validation inference run (10,954 images → fairface_predictions_val.csv)
- **Schema Validation**: `src/bias_aperture/schema.py` (n ≥ 30 sample minimum per subgroup)
- **Inference Script**: `scripts/run_fairface_inference.py`

---

## Status Summary

| Step | Status | File/Output |
|------|--------|------------|
| 1. Download label CSV | Done | `data/fairface-img-margin025-trainval/data/fairface_label_val.csv` (10,954 records) |
| 2. Prepare local FairFace data | Done | Local validation split or `bias-aperture direct-audit` stratified fetch |
| 3. Run inference | Done | 5 canonical prediction CSVs under `data/processed/` (10,954 rows each) |
| 4. Validate schema | Done | `SCHEMA VALID` |
| 5. Generate audit/report | Done | Canonical dossiers under `report/audit_report_val_*_race.{html,pdf}` |

---

**Current state**: Automated stratified fetch (`dataset_fetcher.py`), cached HF inference (`inference.py`), and all five canonical FairFace validation dossiers are complete.

**Next action**: Use `make audit` / `make reconcile` to reproduce or inspect canonical dossiers, or run `bias-aperture direct-audit` for new checkpoints.
