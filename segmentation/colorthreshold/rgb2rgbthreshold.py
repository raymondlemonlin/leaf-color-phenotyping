# Copyright (C) 2026 Raymond Ching-Min Lin
# SPDX-License-Identifier: GPL-3.0-or-later
import cv2
import math
import matplotlib.pyplot as plt
import numpy as np
import os
import pandas as pd
import re
import seaborn as sns
import torch

from tqdm import tqdm


IMG_EXT = ['.jpg', '.jpeg', '.png', '.gif']


def rgb2hsi(img, merge=False, eps=1e-6):
    """
    Convert an RGB image to HSI color space.

    Args:
        img (torch.Tensor):
            Shape (H, W, 3), RGB order, range [0,255]

    Returns:
        H in radians [0, 2pi]
        S in [0,1]
        I in [0,1]
    """
    if img.dtype != torch.float32:
        img = img.float()

    img = img / 255.0

    r = img[..., 0]
    g = img[..., 1]
    b = img[..., 2]

    # Intensity
    I = (r + g + b) / 3.0

    # Saturation
    min_rgb = torch.minimum(torch.minimum(r, g), b)
    sum_rgb = r + g + b + eps
    S = 1 - (3 * min_rgb / sum_rgb)

    # Hue
    numerator = 0.5 * ((r - g) + (r - b))

    denominator = torch.sqrt(
        (r - g) ** 2 +
        (r - b) * (g - b)
    ) + eps

    theta = torch.acos(
        torch.clamp(
            numerator / denominator,
            -1 + eps,
            1 - eps
        )
    )

    H = torch.where(
        b <= g,
        theta,
        2 * math.pi - theta
    )

    if merge:
        return torch.stack([H, S, I], dim=-1)

    return H, S, I


def collect_images(path):
    """
    Collect all supported image files.

    Accepted extensions:
        .jpg, .jpeg, .png, .gif
    """
    imgs = []

    def is_valid_image(file_path):
        if not os.path.isfile(file_path):
            return False

        _, ext = os.path.splitext(file_path)
        return ext.lower() in IMG_EXT

    if os.path.isfile(path):
        if is_valid_image(path):
            imgs.append(path)

    elif os.path.isdir(path):
        for filename in os.listdir(path):
            full_path = os.path.join(path, filename)

            if is_valid_image(full_path):
                imgs.append(full_path)

    return sorted(imgs)


def ask_yes_no(question, default=False):
    """
    Ask a yes/no question in the terminal.
    """
    suffix = ' [Y/n]: ' if default else ' [y/N]: '

    while True:
        answer = input(question + suffix).strip().lower()

        if answer == '':
            return default

        if answer in ['y', 'yes']:
            return True

        if answer in ['n', 'no']:
            return False

        print("Please answer with 'y'/'yes' or 'n'/'no'.")


def summarize_values(values_dict):
    """
    Calculate mean, first quartile, third quartile,
    and pixel count for each channel.
    """
    rows = []

    for channel in ['H', 'S', 'I', 'R', 'G', 'B']:
        values = np.asarray(
            values_dict[channel],
            dtype=np.float32
        )

        if values.size == 0:
            rows.append({
                'channel': channel,
                'mean': np.nan,
                'q1': np.nan,
                'q3': np.nan,
                'pixel_count': 0
            })

        else:
            rows.append({
                'channel': channel,
                'mean': float(np.mean(values)),
                'q1': float(np.quantile(values, 0.25)),
                'q3': float(np.quantile(values, 0.75)),
                'pixel_count': int(values.size)
            })

    return rows


def make_plot_df(values_dict):
    """
    Convert channel values into long-form DataFrame
    for seaborn boxplots.
    """
    all_channels = []
    all_values = []

    for channel in ['H', 'S', 'I', 'R', 'G', 'B']:
        values = np.asarray(
            values_dict[channel],
            dtype=np.float32
        )

        if values.size == 0:
            continue

        all_channels.append(
            np.full(values.shape, channel)
        )
        all_values.append(values)

    if len(all_channels) == 0:
        return pd.DataFrame({
            'channel': [],
            'value': []
        })

    return pd.DataFrame({
        'channel': np.concatenate(all_channels),
        'value': np.concatenate(all_values)
    })


def save_boxplot(values_dict, out_path, title):
    """
    Save one boxplot containing H, S, I, R, G, B.
    """
    df = make_plot_df(values_dict)

    if df.empty:
        return

    plt.figure(figsize=(10, 4))

    sns.boxplot(
        x='channel',
        y='value',
        data=df,
        order=['H', 'S', 'I', 'R', 'G', 'B']
    )

    plt.title(title)
    plt.xlabel('Channel')
    plt.ylabel('Normalized value')
    plt.ylim(0, 1)
    plt.tight_layout()

    plt.savefig(out_path, dpi=200)
    plt.close()


def save_histograms(
    values_dict,
    out_path,
    title,
    num_bins=100,
    value_range=(0.0, 1.0)
):
    """
    Save H, S, I, R, G, B histograms in one image.
    """
    figure, axes = plt.subplots(
        2,
        3,
        figsize=(15, 8)
    )

    axes = axes.flatten()

    for axis, channel in zip(
        axes,
        ['H', 'S', 'I', 'R', 'G', 'B']
    ):
        values = np.asarray(
            values_dict[channel],
            dtype=np.float32
        )

        if values.size == 0:
            axis.set_title(channel)
            axis.set_xlabel('Normalized value')
            axis.set_ylabel('Pixel count')
            axis.set_xlim(
                value_range[0],
                value_range[1]
            )

            axis.text(
                0.5,
                0.5,
                'No pixels',
                ha='center',
                va='center',
                transform=axis.transAxes
            )

            continue

        counts, bin_edges = np.histogram(
            values,
            bins=num_bins,
            range=value_range
        )

        bin_centers = (
            bin_edges[:-1] + bin_edges[1:]
        ) / 2

        bin_width = bin_edges[1] - bin_edges[0]

        axis.bar(
            bin_centers,
            counts,
            width=bin_width,
            align='center'
        )

        axis.set_title(channel)
        axis.set_xlabel('Normalized value')
        axis.set_ylabel('Pixel count')
        axis.set_xlim(
            value_range[0],
            value_range[1]
        )

    figure.suptitle(title, fontsize=14)

    plt.tight_layout(
        rect=[0, 0, 1, 0.96]
    )

    plt.savefig(out_path, dpi=200)
    plt.close()


def save_visual_qc(
    rgb,
    candidate_mask,
    accepted_mask,
    rejected_mask,
    overlay_path,
    accepted_path,
    overlay_alpha=0.45
):
    """
    Save visual quality-control images.

    Outputs:
        1. Original image with rejected pixels overlaid in magenta.
        2. Accepted pixels only, with all other pixels black.
    """
    magenta = np.array(
        [255, 0, 255],
        dtype=np.float32
    )

    # Magenta rejection overlay
    overlay = rgb.astype(np.float32).copy()

    overlay[rejected_mask] = (
        (1.0 - overlay_alpha)
        * overlay[rejected_mask]
        + overlay_alpha
        * magenta
    )

    overlay = np.clip(
        overlay,
        0,
        255
    ).astype(np.uint8)

    # Accepted-only image
    accepted_img = np.zeros_like(rgb)
    accepted_img[accepted_mask] = rgb[accepted_mask]

    cv2.imwrite(
        overlay_path,
        cv2.cvtColor(
            overlay,
            cv2.COLOR_RGB2BGR
        )
    )

    cv2.imwrite(
        accepted_path,
        cv2.cvtColor(
            accepted_img,
            cv2.COLOR_RGB2BGR
        )
    )


def apply_thresholds(
    candidate_mask,
    values_dict,
    h_min=None,
    h_max=None,
    s_min=None,
    s_max=None,
    i_min=None,
    i_max=None,
    r_min=None,
    r_max=None,
    g_min=None,
    g_max=None,
    b_min=None,
    b_max=None
):
    """
    Apply H/S/I/R/G/B thresholds only within candidate_mask.

    All channel arrays must be normalized to [0,1].
    """
    accepted = candidate_mask.copy()

    def apply_minmax(mask, array, minimum, maximum):
        if minimum is not None:
            mask &= array >= minimum

        if maximum is not None:
            mask &= array <= maximum

        return mask

    accepted = apply_minmax(
        accepted,
        values_dict['H'],
        h_min,
        h_max
    )

    accepted = apply_minmax(
        accepted,
        values_dict['S'],
        s_min,
        s_max
    )

    accepted = apply_minmax(
        accepted,
        values_dict['I'],
        i_min,
        i_max
    )

    accepted = apply_minmax(
        accepted,
        values_dict['R'],
        r_min,
        r_max
    )

    accepted = apply_minmax(
        accepted,
        values_dict['G'],
        g_min,
        g_max
    )

    accepted = apply_minmax(
        accepted,
        values_dict['B'],
        b_min,
        b_max
    )

    return accepted


def parse_batch_and_das(filename):
    """
    Parse batch name and DAS from filenames such as:

        260315_0mM_N_1_0DAS_cropped_leaf.png
        260315_0mM_P_1_6DAS_leaf.jpg
        260315_2mM_2DA_leaf.jpeg

    Rule:
        batch name = everything before _nDA or _nDAS
        DAS output is normalized to nDAS
    """
    name = filename
    lower_name = name.lower()

    valid_leaf_suffixes = [
        '_leaf.jpg',
        '_leaf.jpeg',
        '_leaf.png',
        '_leaf.gif'
    ]

    for suffix in valid_leaf_suffixes:
        if lower_name.endswith(suffix):
            name = name[:-len(suffix)]
            break

    match = re.search(
        r'^(.*)_(\d)(DA|DAS)(?=\.|_|$)',
        name,
        flags=re.IGNORECASE
    )

    if match:
        batch_name = match.group(1)
        das_num = int(match.group(2))
        das_label = f'{das_num}DAS'

        return batch_name, das_label, das_num

    return name, None, None


def write_after_means_layout(
    writer,
    detailed_df,
    sheet_name='after_means'
):
    """
    Create one sheet with stacked sections:

        H
        S
        I
        R
        G
        B
        accepted_pixels

    Each section contains:
        rows = 0DAS to 6DAS
        columns = batch names
    """
    color_channels = [
        'H',
        'S',
        'I',
        'R',
        'G',
        'B'
    ]

    desired_das = [
        f'{i}DAS'
        for i in range(7)
    ]

    if detailed_df.empty:
        pd.DataFrame({
            'message': [
                'No detailed data available.'
            ]
        }).to_excel(
            writer,
            sheet_name=sheet_name,
            index=False
        )
        return

    after_df = detailed_df[
        detailed_df['stage'] == 'AFTER_FILTER'
    ].copy()

    if after_df.empty:
        pd.DataFrame({
            'message': [
                'No AFTER_FILTER data available.'
            ]
        }).to_excel(
            writer,
            sheet_name=sheet_name,
            index=False
        )
        return

    metadata = after_df['image'].apply(
        parse_batch_and_das
    )

    after_df['batch_name'] = metadata.apply(
        lambda x: x[0]
    )

    after_df['DAS'] = metadata.apply(
        lambda x: x[1]
    )

    after_df['DAS_num'] = metadata.apply(
        lambda x: x[2]
    )

    after_df = after_df[
        after_df['DAS'].notna()
    ].copy()

    if after_df.empty:
        pd.DataFrame({
            'message': [
                'No filenames could be parsed into batch name and DAS.'
            ],
            'hint': [
                'Check for patterns such as _0DA, _0DAS, _1DA, or _1DAS.'
            ]
        }).to_excel(
            writer,
            sheet_name=sheet_name,
            index=False
        )
        return

    batch_order = (
        after_df[['batch_name']]
        .drop_duplicates()
        .sort_values('batch_name')
        ['batch_name']
        .tolist()
    )

    startrow = 0

    def write_section(
        section_name,
        pivot_df,
        section_startrow
    ):
        section_df = pivot_df.reset_index()

        section_df = section_df.rename(
            columns={'DAS': 'DAS'}
        )

        pd.DataFrame(
            [[section_name]]
        ).to_excel(
            writer,
            sheet_name=sheet_name,
            startrow=section_startrow,
            startcol=0,
            index=False,
            header=False
        )

        section_df.to_excel(
            writer,
            sheet_name=sheet_name,
            startrow=section_startrow + 1,
            startcol=0,
            index=False
        )

        return (
            section_startrow
            + len(section_df)
            + 4
        )

    # H / S / I / R / G / B sections
    for channel in color_channels:
        channel_df = after_df[
            after_df['channel'] == channel
        ].copy()

        pivot_df = channel_df.pivot_table(
            index='DAS',
            columns='batch_name',
            values='mean',
            aggfunc='mean'
        )

        pivot_df = pivot_df.reindex(
            index=desired_das
        )

        pivot_df = pivot_df.reindex(
            columns=batch_order
        )

        startrow = write_section(
            channel,
            pivot_df,
            startrow
        )

    # accepted_pixels section
    accepted_df = (
        after_df[
            [
                'image',
                'batch_name',
                'DAS',
                'accepted_pixels'
            ]
        ]
        .drop_duplicates(subset=['image'])
        .copy()
    )

    accepted_pivot = accepted_df.pivot_table(
        index='DAS',
        columns='batch_name',
        values='accepted_pixels',
        aggfunc='mean'
    )

    accepted_pivot = accepted_pivot.reindex(
        index=desired_das
    )

    accepted_pivot = accepted_pivot.reindex(
        columns=batch_order
    )

    write_section(
        'accepted_pixels',
        accepted_pivot,
        startrow
    )


def save_excel_with_fallback(
    excel_path,
    after_writer_func,
    detailed_df,
    output_root,
    file_prefix
):
    """
    Try openpyxl first, then xlsxwriter.

    If neither Excel engine is available,
    save CSV fallback files.
    """
    last_error = None

    for engine_name in [
        'openpyxl',
        'xlsxwriter'
    ]:
        try:
            with pd.ExcelWriter(
                excel_path,
                engine=engine_name
            ) as writer:

                after_writer_func(
                    writer,
                    detailed_df,
                    sheet_name='after_means'
                )

                detailed_df.to_excel(
                    writer,
                    sheet_name='detailed_summary',
                    index=False
                )

            return True, engine_name, None

        except ModuleNotFoundError as error:
            last_error = error
            continue

    detailed_csv = os.path.join(
        output_root,
        f'{file_prefix}_hsi_threshold_summary_detailed_summary.csv'
    )

    detailed_df.to_csv(
        detailed_csv,
        index=False
    )

    after_csv = os.path.join(
        output_root,
        f'{file_prefix}_hsi_threshold_summary_after_means_unavailable.csv'
    )

    pd.DataFrame({
        'message': [
            'Excel writer package not found, so Excel sheet 1 was not generated.'
        ],
        'error': [
            str(last_error)
        ]
    }).to_csv(
        after_csv,
        index=False
    )

    return False, None, last_error


if __name__ == '__main__':
    device = torch.device(
        'cuda:0'
        if torch.cuda.is_available()
        else 'cpu'
    )

    # =====================================================
    # USER SETTINGS
    # =====================================================
    NUM_BINS = 100

    # All thresholds use normalized values from 0 to 1.
    # Use None to disable a limit.

    H_MIN = 0.10   # maize setting
    H_MAX = None

    S_MIN = 0.10   # maize setting
    S_MAX = None

    I_MIN = None  
    I_MAX = None

    R_MIN = None
    R_MAX = None

    G_MIN = None
    G_MAX = None

    B_MIN = None
    B_MAX = None

    OVERLAY_ALPHA = 0.45
    # =====================================================

    path = (
        input(
            'Input image file or folder path: '
        )
        .strip()
        .strip('"')
        .strip("'")
    )

    generate_plots = ask_yes_no(
        'Generate histograms and boxplots?',
        default=False
    )

    imgs = collect_images(path)

    if len(imgs) == 0:
        print(
            f'No _leaf image found in path: {path}.'
        )
        raise SystemExit

    if os.path.isfile(path):
        input_root = os.path.dirname(path)
    else:
        input_root = path

    output_root = os.path.join(
        input_root,
        'hsi_threshold_review'
    )

    os.makedirs(
        output_root,
        mode=0o777,
        exist_ok=True
    )

    overlay_dir = os.path.join(
        output_root,
        'overlay_rejected_magenta'
    )

    accepted_dir = os.path.join(
        output_root,
        'accepted_only'
    )

    os.makedirs(
        overlay_dir,
        mode=0o777,
        exist_ok=True
    )

    os.makedirs(
        accepted_dir,
        mode=0o777,
        exist_ok=True
    )

    if generate_plots:
        hist_before_dir = os.path.join(
            output_root,
            'histograms_before'
        )

        hist_after_dir = os.path.join(
            output_root,
            'histograms_after'
        )

        box_before_dir = os.path.join(
            output_root,
            'boxplots_before'
        )

        box_after_dir = os.path.join(
            output_root,
            'boxplots_after'
        )

        for directory in [
            hist_before_dir,
            hist_after_dir,
            box_before_dir,
            box_after_dir
        ]:
            os.makedirs(
                directory,
                mode=0o777,
                exist_ok=True
            )

    summary_rows = []

    print('\nRun settings:')
    print(f'Device: {device}')
    print(f'Generate plots: {generate_plots}')
    print(f'H_MIN={H_MIN}, H_MAX={H_MAX}')
    print(f'S_MIN={S_MIN}, S_MAX={S_MAX}')
    print(f'I_MIN={I_MIN}, I_MAX={I_MAX}')
    print(f'R_MIN={R_MIN}, R_MAX={R_MAX}')
    print(f'G_MIN={G_MIN}, G_MAX={G_MAX}')
    print(f'B_MIN={B_MIN}, B_MAX={B_MAX}')
    print(f'Overlay alpha: {OVERLAY_ALPHA}')
    print(f'Images found: {len(imgs)}')

    print('\nProcessing images...')

    for img_path in tqdm(imgs):
        filename = os.path.basename(img_path)
        stem = os.path.splitext(filename)[0]

        bgr = cv2.imread(
            img_path,
            cv2.IMREAD_COLOR
        )

        if bgr is None:
            print(
                f'\nCould not read image: {img_path}'
            )
            continue

        rgb = cv2.cvtColor(
            bgr,
            cv2.COLOR_BGR2RGB
        )

        image_t = torch.from_numpy(
            rgb
        ).to(device)

        gray = cv2.imread(
            img_path,
            cv2.IMREAD_GRAYSCALE
        )

        if gray is None:
            print(
                f'\nCould not read grayscale image: {img_path}'
            )
            continue

        # Exact black pixels are excluded.
        candidate_mask = gray != 0

        if not np.any(candidate_mask):
            print(
                f'\nNo non-black pixels found: {filename}'
            )
            continue

        H_rad, S_t, I_t = rgb2hsi(
            image_t,
            merge=False
        )

        # Normalize hue from radians to [0,1].
        H = (
            H_rad / (2 * math.pi)
        ).detach().cpu().numpy()

        S = S_t.detach().cpu().numpy()
        I = I_t.detach().cpu().numpy()

        R = (
            image_t[..., 0] / 255.0
        ).detach().cpu().numpy()

        G = (
            image_t[..., 1] / 255.0
        ).detach().cpu().numpy()

        B = (
            image_t[..., 2] / 255.0
        ).detach().cpu().numpy()

        full_2d_values = {
            'H': H,
            'S': S,
            'I': I,
            'R': R,
            'G': G,
            'B': B
        }

        accepted_mask = apply_thresholds(
            candidate_mask,
            full_2d_values,
            h_min=H_MIN,
            h_max=H_MAX,
            s_min=S_MIN,
            s_max=S_MAX,
            i_min=I_MIN,
            i_max=I_MAX,
            r_min=R_MIN,
            r_max=R_MAX,
            g_min=G_MIN,
            g_max=G_MAX,
            b_min=B_MIN,
            b_max=B_MAX
        )

        rejected_mask = (
            candidate_mask
            & (~accepted_mask)
        )

        before_values = {
            'H': H[candidate_mask],
            'S': S[candidate_mask],
            'I': I[candidate_mask],
            'R': R[candidate_mask],
            'G': G[candidate_mask],
            'B': B[candidate_mask]
        }

        after_values = {
            'H': H[accepted_mask],
            'S': S[accepted_mask],
            'I': I[accepted_mask],
            'R': R[accepted_mask],
            'G': G[accepted_mask],
            'B': B[accepted_mask]
        }

        before_summary = summarize_values(
            before_values
        )

        after_summary = summarize_values(
            after_values
        )

        candidate_n = int(
            np.sum(candidate_mask)
        )

        accepted_n = int(
            np.sum(accepted_mask)
        )

        rejected_n = int(
            np.sum(rejected_mask)
        )

        rejected_ratio = (
            rejected_n / candidate_n
            if candidate_n > 0
            else np.nan
        )

        for row in before_summary:
            summary_rows.append({
                'image': filename,
                'stage': 'BEFORE_FILTER',
                'channel': row['channel'],
                'mean': row['mean'],
                'q1': row['q1'],
                'q3': row['q3'],
                'pixel_count': row['pixel_count'],
                'candidate_pixels': candidate_n,
                'accepted_pixels': accepted_n,
                'rejected_pixels': rejected_n,
                'rejected_ratio': rejected_ratio
            })

        for row in after_summary:
            summary_rows.append({
                'image': filename,
                'stage': 'AFTER_FILTER',
                'channel': row['channel'],
                'mean': row['mean'],
                'q1': row['q1'],
                'q3': row['q3'],
                'pixel_count': row['pixel_count'],
                'candidate_pixels': candidate_n,
                'accepted_pixels': accepted_n,
                'rejected_pixels': rejected_n,
                'rejected_ratio': rejected_ratio
            })

        save_visual_qc(
            rgb=rgb,
            candidate_mask=candidate_mask,
            accepted_mask=accepted_mask,
            rejected_mask=rejected_mask,
            overlay_path=os.path.join(
                overlay_dir,
                f'{stem}_overlay_magenta.png'
            ),
            accepted_path=os.path.join(
                accepted_dir,
                f'{stem}_accepted.png'
            ),
            overlay_alpha=OVERLAY_ALPHA
        )

        if generate_plots:
            save_histograms(
                before_values,
                os.path.join(
                    hist_before_dir,
                    f'{stem}_before_histograms.png'
                ),
                f'{filename} - HSIRGB Histograms Before Filter',
                num_bins=NUM_BINS
            )

            save_histograms(
                after_values,
                os.path.join(
                    hist_after_dir,
                    f'{stem}_after_histograms.png'
                ),
                f'{filename} - HSIRGB Histograms After Filter',
                num_bins=NUM_BINS
            )

            save_boxplot(
                before_values,
                os.path.join(
                    box_before_dir,
                    f'{stem}_before_boxplot.png'
                ),
                f'{filename} - Boxplot Before Filter'
            )

            save_boxplot(
                after_values,
                os.path.join(
                    box_after_dir,
                    f'{stem}_after_boxplot.png'
                ),
                f'{filename} - Boxplot After Filter'
            )

    detailed_df = pd.DataFrame(
        summary_rows
    )

    folder_prefix = os.path.basename(
        os.path.normpath(input_root)
    )

    if folder_prefix == '':
        folder_prefix = 'output'

    excel_path = os.path.join(
        output_root,
        f'{folder_prefix}_hsi_threshold_summary.xlsx'
    )

    excel_saved, engine_used, last_error = (
        save_excel_with_fallback(
            excel_path=excel_path,
            after_writer_func=write_after_means_layout,
            detailed_df=detailed_df,
            output_root=output_root,
            file_prefix=folder_prefix
        )
    )

    print('\nDone.')
    print(
        f'All outputs saved in: {output_root}'
    )

    if excel_saved:
        print(
            f'Excel summary saved in: '
            f'{excel_path} '
            f'(engine={engine_used})'
        )

    else:
        print(
            'Excel file was not generated because '
            'no Excel writer engine was installed.'
        )
        print(
            f'Last error: {last_error}'
        )
