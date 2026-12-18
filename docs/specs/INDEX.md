# SPEC Index — ARTY

Tra [STATUS](../STATUS.md#spec-tracker) để biết tiến độ, bằng chứng và trạng thái duyệt. Hiện có **28 SPEC** ([ADR-024](../DECISIONS.md#adr-024) thêm S027 và S028 vào Phase 2). Triển khai theo phụ thuộc, mặc định tuần tự theo thứ tự các hàng trong bảng; trong Phase 2, S027 và S028 nằm giữa S012 và S013 dù mã số lớn hơn. Một SPEC active tại một thời điểm. S004 sở hữu F28 và tạo bản đồ thời gian. S006 dùng bản đồ để phát hai clip đồng bộ. Chỉ tính F28 hoàn thành sau khi cả hai được nghiệm thu. SPEC đổi UI theo [UI-REVIEW](../UI-REVIEW.md).

| ID | Phase | File | Scope | Dependencies |
|---|---:|---|---|---|
| S001 | 1 | [FOUNDATION](SPEC-001-FOUNDATION.md) | Enabler | — |
| S002 | 1 | [VIDEO-INPUT](SPEC-002-VIDEO-INPUT.md) | F09, F11, F25, B01 | S001 |
| S003 | 1 | [POSE-MOTION](SPEC-003-POSE-MOTION.md) | F13, F15, F18, F26 | S002 |
| S004 | 1 | [MOTION-COMPARISON](SPEC-004-MOTION-COMPARISON.md) | F27, F28, F31 | S003 |
| S005 | 1 | [EVIDENCE-FEEDBACK](SPEC-005-EVIDENCE-FEEDBACK.md) | F19, F20, F34, F35, B02 | S003, S004 |
| S006 | 1 | [REVIEW-PLAYER](SPEC-006-REVIEW-PLAYER.md) | F24 | S003, S004, S005 |
| S007 | 2 | [AUTH-PROFILE](SPEC-007-AUTH-PROFILE.md) | F01, F02, F03, F04, F05, F06, F07, F08 | S001 |
| S008 | 2 | [DIRECT-UPLOAD](SPEC-008-DIRECT-UPLOAD.md) | Enabler | S002, S007 |
| S009 | 2 | [ASYNC-ANALYSIS-JOBS](SPEC-009-ASYNC-ANALYSIS-JOBS.md) | Enabler | S005, S007, S008 |
| S010 | 2 | [CAPTURE](SPEC-010-CAPTURE.md) | F10 | S002, S007 |
| S011 | 2 | [SCORING-HIGHLIGHTS](SPEC-011-SCORING-HIGHLIGHTS.md) | F21, F22, F23 | S005, S006, S009 |
| S012 | 2 | [HISTORY-PROGRESS](SPEC-012-HISTORY-PROGRESS.md) | F41, F42, F43 | S007, S009, S011 |
| S027 | 2 | [TRAINING-SESSION](SPEC-027-TRAINING-SESSION.md) | F51 (mở rộng, ADR-024) | S005, S007, S009, S011, S012 |
| S028 | 2 | [DRILL-ASSESSMENT-RETRY](SPEC-028-DRILL-ASSESSMENT-RETRY.md) | F52, F53, F54 (mở rộng, ADR-024) | S002, S004, S005, S008, S009, S010, S011, S012, S027 |
| S013 | 2 | [PRIVACY-DELETION](SPEC-013-PRIVACY-DELETION.md) | B03 | S007, S008, S009, S012, S027, S028 |
| S014 | 2 | [ENTITLEMENTS-BILLING](SPEC-014-ENTITLEMENTS-BILLING.md) | B04, B05 | S007, S009, S013, S028 |
| S015 | 2 | [MVP-RELEASE-GATE](SPEC-015-MVP-RELEASE-GATE.md) | Enabler | S006, S008, S009, S010, S011, S012, S013, S014, S027, S028 |
| S016 | 3 | [ADVANCED-MOTION](SPEC-016-ADVANCED-MOTION.md) | F16, F17 | S003, S015 |
| S017 | 3 | [PRO-OVERLAY-SIMILARITY](SPEC-017-PRO-OVERLAY-SIMILARITY.md) | F29, F30, F32 | S004, S006, S016 |
| S018 | 3 | [REFERENCE-LIBRARY](SPEC-018-REFERENCE-LIBRARY.md) | F33 | S013, S017 |
| S019 | 3 | [PLAYER-INSIGHTS-REPORTS](SPEC-019-PLAYER-INSIGHTS-REPORTS.md) | F44, F45, F46, F50 | S012, S016, S017 |
| S020 | 4 | [SKILL-CLASSIFICATION-BALL](SPEC-020-SKILL-CLASSIFICATION-BALL.md) | F12, F14 | S003, S016, S018 |
| S021 | 4 | [PERSONAL-TRAINING](SPEC-021-PERSONAL-TRAINING.md) | F36, F37, F38 | S019, S020, S027, S028 |
| S022 | 4 | [AI-COACH-CHAT](SPEC-022-AI-COACH-CHAT.md) | F39 | S019, S021 |
| S023 | 5 | [LIVE-COACHING](SPEC-023-LIVE-COACHING.md) | F40 | S020, S021, S022 |
| S024 | 5 | [CHALLENGES-ACHIEVEMENTS](SPEC-024-CHALLENGES-ACHIEVEMENTS.md) | F47, F48 | S018, S019, S021 |
| S025 | 5 | [SHARE-COMPARISON](SPEC-025-SHARE-COMPARISON.md) | F49, B06 | S006, S013, S017, S018 |
| S026 | 5 | [SCALE-READINESS](SPEC-026-SCALE-READINESS.md) | Enabler | S015, S023, S024, S025 |

## Thứ tự triển khai dự kiến
- Phase 1 (PoC): S001 → S002 → S003 → S004 → S005 → S006
- Phase 2 (MVP): S007 → S008 → S009 → S010 → S011 → S012 → **S027 → S028** → S013 → S014 → S015
- Phase 3 (Pro): S016 → S017 → S018 → S019
- Phase 4 (Coach): S020 → S021 → S022
- Phase 5 (Growth): S023 → S024 → S025 → S026

Đây là thứ tự dự kiến. Phụ thuộc trong bảng là phụ thuộc trực tiếp (SPEC có hợp đồng mà SPEC này đọc hoặc gọi; một số cạnh cũng suy ra được qua đường khác và vẫn được ghi để hợp đồng rõ ràng), không có vòng và không có cạnh tới SPEC đứng sau. S027 không phụ thuộc S019–S022; S012 không phụ thuộc S027/S028 (S012 định nghĩa hợp đồng lịch sử, S027/S028 ghi vào). Mã F51–F54 là mở rộng của [ADR-024](../DECISIONS.md#adr-024), không thuộc baseline 50 F + 6 B.
