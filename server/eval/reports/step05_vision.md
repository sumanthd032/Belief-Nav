## E-05-02 Vision stack check (P0.2)

NVIDIA RTX PRO 4500 Blackwell, torch 2.14.1+cu130; peak VRAM allocated by PyTorch 1236 MiB.

| block | result | pass |
|---|---|---|
| sfm_pycolmap | incremental {'registered': 40, 'points3D': 800, 'seconds': 1.4, 'median_center_err_rel_scene': 0.0}; global {'registered': 40, 'points3D': 800, 'seconds': 1.33, 'median_center_err_rel_scene': 0.0} | True |
| match_aliked_lightglue | keypoints [2048, 2048]; matches 918; geometric_inliers 891; extract_ms_two_images 25.5; match_ms 20.2 | True |
| pnp_gravity_gate | inliers 360; outliers_injected 240; rot_err_deg 0.0064; pos_err_m 0.0002; tilt_deg 0.0062; tilt_wrong_deg 9.96; gate_deg 4.0; ms 3.7 | True |
| retrieval_megaloc | dim 8448; same_place_sim [0.796, 0.316]; cross_place_sim_max 0.035; ms_per_image_batch4 5.8; load_s 2.4 | True |
| ocr_doctr | read ['CR', '504']; ms 25.5 | True |
| hloc_sacre_coeur | images 10; registered 10; points3D 2808; mean_reproj_px 0.85; features_and_matching_s 2.2; reconstruction_s 2.4 | True |

