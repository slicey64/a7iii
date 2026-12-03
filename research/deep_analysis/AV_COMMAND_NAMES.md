# A7III av command names (fw 4.04, table `0x64739ca0`)

Recovered by resolving PC-relative debug-string references; see `scripts/picmap.py`.
Names and parameter names are the firmware's own strings, not inferred labels.

- Commands in table: 322
- With a recovered name: 269
- With a checker function name: 207
- With recovered parameter names: 207
- Name prefixes: SET 211, PID 45, ZOOM 3, FOCUS 2, CNT 1, EXT 1, CHANGE 1, BRACKET 1

| ID | flag | name | checker fn | parameters |
|---|:-:|---|---|---|
| 0x4000 | 0 | SET_MOVIE_FORMAT | CheckSetMovieFormat | mov_size_req, frate_req, mov_aspect_req, mov_sizeh_req |
| 0x4001 | 0 |  |  |  |
| 0x4002 | 1 | SET_HSMOVIE_REC_TIME | CheckSetHSmovieRecTime | hsrec_time |
| 0x4003 | 1 | SET_ZM_DRIVE | CheckSetZoomDrive | zoom_speed, zoom_drive, zoom_trigger |
| 0x4004 | 1 | SET_FACE_DETECTION_MODE |  |  |
| 0x4005 | 0 |  |  |  |
| 0x4006 | 0 | SET_TELE_MACRO | CheckSetTeleMacro | tele_macro |
| 0x4007 | 0 | SET_AF_LIGHT | CheckSetAfLight | af_light |
| 0x4009 | 1 | SET_TRACKING_OFF |  |  |
| 0x400a | 1 |  |  |  |
| 0x400c | 1 | SET_WB_MODE | CheckSetWBMode | wb_mode, wb_adjust_LB, wb_adjust_CC, wb_adjust_LB_Decimal, wb_adjust_CC_Decimal, wb_color_temp, wb_daylight_level |
| 0x400d | 1 | SET_WB_SHIFT | CheckSetWBShift | wb_shift_LB |
| 0x400e | 1 | SET_DRIVE_MODE | CheckSetDriveMode | drive_mode, drive_speed, burst_count_max |
| 0x400f | 1 | SET_SELF_TIMER | CheckSetSelfTimer | self_timer |
| 0x4010 | 1 | SET_TC_ON_STILL | CheckSetTcOnStill | is_on_still |
| 0x4011 | 1 | SET_TC_CAP_MODE | CheckSetTcCapMode | is_cap_mode |
| 0x4012 | 1 | SET_TC_ON_MOVIE | CheckSetTcOnMovie | is_on_movie |
| 0x4013 | 1 | SET_TC_MODE | CheckSetTcMode | is_mode |
| 0x4014 | 1 | SET_TC_TYPE | CheckSetTcType | is_type |
| 0x4015 | 0 | SET_EZOOM_ON | CheckSetEzoomOn | ezoom_mode, ezoom_rate, ezoom_rate_dec |
| 0x4016 | 0 | SET_DRO_LEVEL | CheckSetDroLevel | DROLevel |
| 0x4017 | 0 | SET_HDR_LEVEL | CheckSetHdrLevel | HDRLevel |
| 0x4018 | 0 | SET_CONVERT_LENS_MODE | CheckSetConvertLensMode | conv_lens |
| 0x4019 | 1 | SET_NR_LEVEL | CheckSetNRLevel | nr_level |
| 0x401a | 1 | SET_LONG_EXP_NR | CheckSetLongExpNR | long_exp_nr |
| 0x401b | 1 | SET_CAP_MODE | CheckSetCapMode | cap_mode, drive_speed, cap_stop_enable, stl_file_format, burst_count_max |
| 0x401c | 1 | SET_BRACKET_MODE | CheckSetBracketMode | bracket_mode, bracket_ev_width, bracket_ev_step, bracket_level, bracket_order |
| 0x401d | 0 | SET_SCN_MODE | CheckSetScnMode | scene, stl_mov_select |
| 0x401e | 0 | SET_ISCN_MODE | CheckSetIscnMode | iscn_mode |
| 0x4020 | 0 | SET_IR_LIGHT | CheckSetIrLight | ir_light |
| 0x4021 | 0 | SET_STROBE_MODE | CheckSetStrobeMode | StrobeMode, StrobeWirelessMode |
| 0x4022 | 0 | SET_P_SHIFT_DRIVE | CheckSetPShiftDrive | sc_PShiftDrive, uc_PShiftTimeout |
| 0x4023 | 0 | SET_SHUT_DRIVE | CheckSetShutDrive | sc_ShutDrive |
| 0x4024 | 0 | SET_STROBE_EV_SHIFT | CheckSetStrobeEvShift | sc_StrobeEvShift, StrobeEvStep |
| 0x4025 | 0 | SET_RED_EYE_REDUCTION_MODE | CheckSetRedEyeReductionMode | RedEyeReductionMode |
| 0x4026 | 0 |  |  |  |
| 0x4027 | 0 | SET_FOCUS_DRIVE | CheckSetFocusDrive | focus_speed |
| 0x4028 | 0 | SET_AF_DRIVE_SPEED | CheckSetAfDriveSpeed | af_drive_speed |
| 0x4029 | 0 |  | CheckSetAfArea | af_area, af_area_alt, spotX, spotY, focus_area_local_num, focus_area_semiwide_num, focus_area_semiwide_num_ex, focus_area_semimulti_num, spot_size, focus_area_tracking_mode |
| 0x402a | 0 | SET_AF_MODE | CheckSetAfMode | app_af_mode, af_mode, rev_af_mode |
| 0x402b | 0 | SET_AF_REQUEST | CheckSetAfRequest | af_request |
| 0x402c | 0 | SET_STROBE_CHARGE_ENABLE | CheckSetStrobeChargeEnable | b_StrobeChargeEnable |
| 0x402d | 0 | SET_STROBE_POPUP | CheckSetStrobePopup | b_StrobePopup |
| 0x402e | 0 | SET_HOTSHOE_STROBE | CheckSetHotshoeStrobe | HotshoeStrobe |
| 0x402f | 0 | SET_HOTSHOE_LANC_STROBE | CheckSetHotshoeLancStrobe | HotshoeLancStrobe |
| 0x4030 | 0 | SET_CA_EXT_STROBE | CheckSetCaExtStrobe | CaExtStrobeStatus, CaExtStrobeMode |
| 0x4031 | 0 | SET_IRIS_DRIVE | CheckSetIrisDrive | sc_IrisDrive, iris_switch, us_iris_abs_no, us_iris_cont |
| 0x4032 | 0 | SET_ISO_SPEED_RATE | CheckSetIsoSpeedRate | IsoSpeedRate, IsoSpeedRateMin, IsoSpeedRateMax, IsoSpeedRateMinAvailable, IsoSpeedRateMaxAvailable, MultiShotNRLevel |
| 0x4033 | 1 | SET_DISP_RESOLUTION | CheckSetDispResolution | disp_resolution |
| 0x4034 | 1 |  |  |  |
| 0x4035 | 1 | SET_CUSTOM_WB_SAVE | CheckSetCustomWBSave | custom_wb_save_ch |
| 0x4036 | 0 | SET_STILL_FORMAT | CheckSetStillFormat | stl_aspect, stl_jpg_quality, stl_size_type, stl_raw_format |
| 0x4037 | 1 | SET_AF_REQUEST | CheckSetPanoramaSetup | sweep_direction, sweep_length |
| 0x4038 | 0 | SET_AE_METER_MODE | CheckSetAeMeterMode | AeMeter, AeMeterSpotSize |
| 0x4039 | 1 | SET_COLOR_MODE | CheckSetColorMode | color_mode |
| 0x403a | 1 | SET_CONTRAST | CheckSetContrast | contrast |
| 0x403b | 1 | SET_SATURATION | CheckSetSaturation | saturation |
| 0x403c | 1 | SET_SHARPNESS | CheckSetSharpness | sharpness |
| 0x403d | 1 | SET_BRIGHTNESS | CheckSetBrightness | brightness |
| 0x403e | 1 | SET_ZONE | CheckSetZone | zone |
| 0x403f | 1 | SET_ANTI_BLINK_MODE | CheckSetAntiBlinkMode | anti_blink_mode |
| 0x4040 | 0 |  |  |  |
| 0x4046 | 0 | SET_EV_STEP | CheckSetEvStep | EvStep |
| 0x4047 | 0 |  |  |  |
| 0x4048 | 0 | SET_MANUAL_EXPOSURE_DRIVE | CheckSetManualExposureDrive | sc_ExposureDrive |
| 0x404d | 0 | SET_HOUSING_MODE | CheckSetHousingMode | housing |
| 0x404e | 1 | SET_MOVIE_COLOR_SPACE | CheckSetMovieColorSpace | movie_color_space |
| 0x404f | 0 |  |  |  |
| 0x4050 | 0 | SET_P_SHIFT_RESET |  |  |
| 0x4051 | 1 | SET_STILL_COLOR_SPACE | CheckSetStillColorSpace | still_color_space |
| 0x4052 | 1 | SET_REQ_CUSTOM_WB_DATA | CheckSetReqCustomWBData | custom_wb_req_data_ch |
| 0x4053 | 0 | SET_SPOT_METER_FOCUS | CheckSetSpotMeterFocus | us_SpotMeterFocusX, us_SpotMeterFocusY |
| 0x4054 | 0 | SET_EYE_START_AF | CheckSetEyeStartAF | eye_start_af |
| 0x4055 | 0 | SET_EXPOSURE_BIAS | CheckSetExposureBias | sc_ExposureBias, ExposureBiasStep, uc_ExposureBiasSW |
| 0x4056 | 1 | SET_BACKGROUND_DEFOCUS_LEVEL | CheckSetBackgroundDefocusLevel | bg_focus_level |
| 0x4057 | 1 | SET_KKNR_LEVEL | CheckSetKKNRLevel | kknr_level |
| 0x4058 | 0 | SET_DIAL_SPINAL | CheckSetDialSpinal | dial_spinal |
| 0x4059 | 0 | SET_FADER_STATUS | CheckSetFaderStatus | uc_FaderStatus |
| 0x405a | 0 | SET_FOCUS_MACRO_MODE | CheckSetFocusMacroMode | focus_macro |
| 0x405b | 0 | SET_AUTO_BACKLIGHT_MODE | CheckSetAutoBacklightMode | uc_AutoBacklightMode |
| 0x405c | 1 | SET_TRACKING_OFF |  |  |
| 0x405d | 0 | SET_ND_MODE | CheckSetNDMode | uc_NDMode |
| 0x405e | 0 | SET_AEL |  |  |
| 0x405f | 0 | SET_AEL_MODE |  |  |
| 0x4060 | 0 | SET_CINEMATONE_MODE | CheckSetCinematoneMode | cinematone_mode |
| 0x4061 | 0 | SET_VIDEO_LIGHT_MODE | CheckSetVideoLightMode | video_light_mode |
| 0x4062 | 0 | SET_VIDEO_LIGHT_LEVEL | CheckSetVideoLightLevel | video_light_level |
| 0x4063 | 1 | SET_PANTILT_AUTOCAPTURE | CheckSetPantiltAutocapture | PantiltAutocapture |
| 0x4064 | 0 | SET_TOUCH_SPOT_METER | CheckSetTouchSpotMeter | us_SpotMeterX, us_SpotMeterY |
| 0x4065 | 0 | SET_TOUCH_SPOT_FOCUS | CheckSetTouchSpotFocus | spotX, spotY |
| 0x4066 | 0 | SET_PICTUREPROFILE | CheckSetPictureProfile | PP_ColorMode, PP_ColorModeLevel, PP_WBShiftLB, PP_WBShiftCC, PP_WBShiftRgain, PP_WBShiftBgain, PP_WBShiftFilterType, PP_ColorDepthRed, PP_ColorDepthGreen, PP_ColorDepthBlue, PP_ColorDepthCyan, PP_ColorDepthMagenta, PP_ColorDepthYellow, PP_ColorSaturation, PP_ColorHue, PP_BlackLevel, PP_BlackGammaRange, PP_BlackGammaLevel, PP_GammaType, PP_KneeMode, PP_KneeMaxPoint, PP_KneeSense, PP_KneePoint, PP_KneeSlope, PP_DetailMode, PP_DetailLevel, PP_DetailVHBalance, PP_DetailBWBalance, PP_DetailLimit, PP_DetailCrispening, PP_DetailHighlightDetailSet, PP_color_correct_type, PP_color_correct_ch, PP_color_correct_phase1, PP_color_correct_range1, PP_color_correct_saturation1, PP_color_correct_rev_saturation1, PP_color_correct_rev_hue1, PP_color_correct_phase2, PP_color_correct_range2, PP_color_correct_saturation2, PP_color_correct_rev_saturation2, PP_color_correct_rev_hue2, PP_Mode |
| 0x4067 | 0 | SET_SETTING_LOAD |  |  |
| 0x4068 | 0 | SET_SETTING_SAVE |  |  |
| 0x406a | 0 | SET_AGC_LIMIT | CheckSetAgcLimit | sc_AgcLimit, uc_AgcLimitMode |
| 0x406b | 0 | SET_IRIS_DRIVE_MODE | CheckSetIrisDriveMode | uc_IrisDriveMode |
| 0x406c | 0 | SET_SHUT_DRIVE_MODE | CheckSetShutDriveMode | uc_ShutDriveMode |
| 0x406d | 0 | SET_AUTOLOCK_MODE | CheckSetAutoLockMode | uc_AutoLockMode |
| 0x406e | 0 | SET_STILLDATE_STAMP_MODE | CheckSetStillDateStampMode | still_date_stamp_mode |
| 0x406f | 0 | SET_STILLDATE_STAMP_STYLE | CheckSetStillDateStampStyle | still_date_stamp_style |
| 0x4070 | 0 | SET_HOTSHOE_VIDEO_LIGHT | CheckSetHotShoeVideoLight | hotshoe_video_light |
| 0x4071 | 0 | SET_IR_LIGHT | CheckSetHotShoeIrLight | hotshoe_ir_light |
| 0x4072 | 0 | SET_EXP_COMP | CheckSetExpCmp | exp_comp |
| 0x4073 | 0 | SET_PRIORITY_SETUP | CheckSetPrioritySetupAfRelease | priority_setup, priority_setup_af_c |
| 0x4074 | 0 | CNT |  |  |
| 0x4075 | 0 | SET_AXIS_CALIBRATION_STBY |  |  |
| 0x4076 | 0 | SET_AXIS_CALIBRATION_START |  |  |
| 0x4077 | 0 | SET_AXIS_CALIBRATION_CANCEL |  |  |
| 0x4078 | 0 | SET_PARALLAX_CALIBRATION_DRIVE | CheckSetParallaxCalibrationDrive | parallax_calibration_drive |
| 0x4079 | 0 | SET_PARALLAX_CALIBRATION_RESET |  |  |
| 0x407a | 0 | SET_S1AF | CheckSetS1Af | s1af |
| 0x407b | 0 | SET_M_SHIFT_DRIVE | CheckSetSyncMShiftDrive | sc_MShiftDrive |
| 0x407c | 0 | SET_STROBE_CONTROL_MODE | CheckSetStrobeControlMode | StrobeControlMode |
| 0x407d | 0 | SET_DEFOCUS_CONTROL | CheckSetBackgroundDefocusControl | defocus_cont |
| 0x407f | 0 | SET_AUTO_ADVANCE_CONT | CheckSetAutoAdvanceCont | auto_advance_cont |
| 0x4080 | 0 | SET_FOCUS_CONT_DRIVE | CheckSetFocusContDrive | focus_cont_drive_dir |
| 0x4082 | 0 | SET_FOCUS_ZOOM_CAUTION_REQ | CheckSetFocusZoomCautionReq | focus_zoom_caution_req |
| 0x4083 | 0 | SET_AF_ADJUST | CheckSetAfAdjust | af_adjust_mode, af_adjust_value_user, af_adjust_value_service |
| 0x4084 | 0 | SET_OPTICAL_PREVIEW | CheckSetOpticalPreview | optical_preview |
| 0x4085 | 0 | SET_NO_LENS_RELEASE_MODE | CheckSetNoLensRelease | optical_preview |
| 0x4087 | 0 | SET_AUTO_ADVANCE_IMAGE_EXTRACT | CheckSetAutoAdvanceImageExtract | auto_advance_image_extract |
| 0x4089 | 0 | EXT_STROBE_STATUS | CheckSetEMntExtStrobe | e_mnt_ext_strobe_mode |
| 0x408b | 0 | CHANGE_AF_MF_MODE | CheckSetChangeAfMfMode | change_af_mf_mode |
| 0x408c | 0 | FOCUS_HOLD_MODE | CheckSetFocusHoldMode | focus_hold_mode |
| 0x408d | 0 | BRACKET_STATE_CLEAR |  |  |
| 0x408e | 0 | SET_EZOOM_RESET_REQ |  |  |
| 0x408f | 0 | SET_O_U_CRANK_MODE | CheckSetOUCrankMode | uc_OUCrankMode, uc_OUCrankFrameRate |
| 0x4090 | 0 | SET_NOTIFY_MODE |  |  |
| 0x4091 | 0 | SET_AF_MODE_UPDATE |  |  |
| 0x4093 | 0 | PID_SET_RESTORE_MANUAL_VALUE |  |  |
| 0x4095 | 0 | SET_STROBE_TEST |  |  |
| 0x4096 | 0 | SET_DATE_REC_MODE | CheckSetDateRecMode | date_rec_mode |
| 0x4097 | 0 | SET_POWER_OFF_DETECT | CheckSetPowerOffDetect | DetectPowerOffFactor |
| 0x4098 | 0 | SET_LIVEVIEW_DISPLAY | CheckSetLiveviewDisplay | lv_reflect |
| 0x4099 | 0 | SET_FRONT_ESHUTTER | CheckSetFrontEshutter | front_eshutter |
| 0x409a | 0 | SET_PICTURE_EFFECT | CheckSetPictureEffect | picture_effect, toy_camera_effect, toy_camera_shd_level, posterization_effect, part_color_effect, rough_monochrome_effect_grainy_level, soft_focus_effect_level, hdr_art_effect_level, miniature_focus_area, watercolor_effect_level, illust_effect_level, soft_high_key_effect |
| 0x409c | 0 | SET_CWB_SETTING_DISPLAY | CheckSetCWBSettingDisplay | custom_wb_setting_display |
| 0x409d | 0 |  |  |  |
| 0x409e | 1 | SET_FACE_RECORD | CheckSetFaceRecordMode | face_record_on |
| 0x40a0 | 0 | SET_SUPER_RESOLUTION | CheckSetSuperResolution | super_resolution |
| 0x40a1 | 0 | SET_SHADING_CORRECTION | CheckSetShadingCorrection | shading_correction |
| 0x40a2 | 0 | SET_CHROMA_ABERR_CORRECTION | CheckSetChromaAberrCorrection | chroma_aberr_correction |
| 0x40a3 | 0 | SET_DISTORTION_CORRECTION | CheckSetDistortionCorrection | distortion_correction |
| 0x40a5 | 0 | SET_MANUAL_STROBE_LEVEL | CheckSetManualStrobeLevel | manual_strobe_level |
| 0x40a6 | 1 | SET_ | CheckSetObjectTrackingMode | object_tracking_mode |
| 0x40a7 | 1 | SET_EXPAND_FOCUS_TIME | CheckSetExpandFocusTime | expand_focus_time |
| 0x40a8 | 0 | SET_AEL | CheckSetAELockMode | front_eshutter |
| 0x40a9 | 1 | SET_EXPAND_FOCUS_SPINAL | CheckSetExpandFocusSpinal | expand_focus_spinal |
| 0x40aa | 1 | SET_MF_ASSIST_MODE | CheckSetMfAssistMode | mf_assist_mode |
| 0x40ab | 0 | SET_LENS_CORRECTION_DATA | CheckSetLensCorrectionData | lens_distortion_data, lens_shading_data, lens_chroma_aberr_data, lens_pfr_data |
| 0x40ac | 0 | SET_M | CheckSetManualExposureMode | uc_ManualExposureMode |
| 0x40ad | 0 | SET_SMILEL_SHUTTER_MODE | CheckSetSmileShutterMode | smile_shutter_mode |
| 0x40ae | 0 | SET_AUTO_REVIEW_TIME | CheckSetAutoReviewTime | front_eshutter |
| 0x40af | 0 | SET_E_TELECON | CheckSetETelecon | is_telecon_on |
| 0x40b0 | 0 | SET_MOVREC_MODE | CheckSetMovieRecMode | movrec_mode_req |
| 0x40b1 | 0 | SET_PARALLAX_CALIBRATION_MODE | CheckSetParallaxCalibrationMode | parallax_calibration_mode |
| 0x40b2 | 0 | SET_S1_KEYON | CheckSetS1KeyOn | s1_key_on |
| 0x40b3 | 0 | SET_ENTER_KEYON | CheckSetEnterKeyOn | enter_key_on |
| 0x40b4 | 0 | SET_FALL_DETECTION_MODE | CheckSetFallDetectionMode | FallDetectionMode |
| 0x40b5 | 0 | SET_AUTO_FRAMING_MODE | CheckSetAutoFramingMode | auto_framing_mode |
| 0x40b6 | 0 | SET_FACE_PRIORITY_TRACKING_MODE | CheckSetFacePriorityTrackingMode | face_priority_tracking_mode |
| 0x40b7 | 0 | SET_EXT_ND_MODE | CheckSetExtNdMode | ExtNdMode |
| 0x40b8 | 0 | FATAL |  |  |
| 0x40b9 | 0 | SET_DIRECT_ZOOM | CheckSetDirectZoom | ul_direct_zoom_mag |
| 0x40ba | 0 | SET_PROFILE_LOAD |  |  |
| 0x40bb | 0 | SET_PROFILE_SAVE |  |  |
| 0x40bc | 1 | SET_FACE_SELECT |  |  |
| 0x40bd | 0 | SET_RAW_EXTERNAL_OUTPUT | CheckSetRAWExternalOutput | raw_external_output, output_mode, front_eshutter |
| 0x40be | 0 | SET_PUSH_AUTO_IRIS_MODE | CheckSetPushAutoIrisMode | PushAutoIrisMode |
| 0x40bf | 0 | SET_SHOT_TRANSITION_MODE | CheckSetShotTransitionMode | ShotTransitionMode |
| 0x40c0 | 0 | SET_SHOT_TRANSITION_STORE | CheckSetShotTransitionStore | ShotTransitionStore |
| 0x40c1 | 0 | SET_SHOT_TRANSITION_EXEC | CheckSetShotTransitionExec | ShotTransitionExec, ShotTransitionTime |
| 0x40c2 | 0 |  | CheckSetFrameLockOnSteadyShot | uc_frame_lock_on |
| 0x40c3 | 0 |  |  |  |
| 0x40c7 | 0 |  | CheckSetManualLensCorrection | manual_lens_correction_sw, color_shd_R_level, color_shd_B_level, color_shd_mid_level, shd_level, shd_mid_level, chroma_aberr_R_level, chroma_aberr_B_level, distortion_level, distortion_mid_level |
| 0x40c8 | 0 | SET_COLOR_CORRECT | CheckSetColorCorrect | uc_color_correct_type, uc_color_correct_ch, us_color_correct_phase1, uc_color_correct_range1, uc_color_correct_saturation1, sc_color_correct_rgain1, sc_color_correct_bgain1, us_color_correct_phase2, uc_color_correct_range2, uc_color_correct_saturation2, sc_color_correct_rgain2, sc_color_correct_bgain2 |
| 0x40c9 | 0 | ZOOM_SPEED_SETTING | CheckSetZoomSpeedSetting | zm_speed_setting |
| 0x40ca | 0 | SET_WB_LOCK | CheckSetWBLock | wb_lock |
| 0x40cb | 0 | SET_DIRECT_ZOOM |  |  |
| 0x40cc | 0 | SET_CRANK_CONTROL_MODE | CheckSetCrankControlMode | image_frame_rate, slow_rec_quality |
| 0x40cd | 0 | SET_TOUCH_SPOT_COLOR | CheckSetTouchSpotColor | touch_spot_color_X, touch_spot_color_Y |
| 0x40ce | 0 |  | CheckSetShutLowLimit | ul_ShutLowLimit |
| 0x40cf | 0 | SET_SHOT_TRANSITION_CHECK | CheckSetShotTransitionCheck | ShotTransitionCheck, ShotTransitionTime |
| 0x40d0 | 0 |  | CheckSetUnderwaterMode | underwater_mode |
| 0x40d1 | 0 |  | CheckSetMovieAFSensibility | movie_af_sensibility |
| 0x40d2 | 0 |  | CheckSetAPSCMode | e_apsc_mode, cap_crop_type |
| 0x40d4 | 0 |  | CheckSetImagerFrameSize | e_set_img_frame_size, cap_crop_type |
| 0x40d5 | 0 | SET_S1AEL | CheckSetS1AELock | s1aelock |
| 0x40d7 | 0 |  | CheckSetHybridAFMode | set_hybrid_af_mode |
| 0x40d8 | 0 |  | CheckSetFocalPlanePhaseDetection | set_focal_plane_phase_detection |
| 0x40d9 | 0 |  | CheckSetAFRangeLimit | set_af_range_limit |
| 0x40da | 0 |  | CheckSetAFRangeLimitDrive | af_range_limit_drive_near |
| 0x40db | 0 |  | CheckSetMovieAutoSlowShutMode | MovieAutoSlowshutMode |
| 0x40dc | 0 | ZOOM_DRIVE_ASSIGN | CheckSetZoomDriveAssign | uc_zoom_drive_asign |
| 0x40dd | 0 | ZOOM_DRIVE_SPEED | CheckSetZoomDriveSpeed | uc_zoom_speed_type, ul_zoom_fixed_speed_num, ul_zoom_fixed_speed_denom |
| 0x40de | 1 | SET_VIEW_ANGLE_TYPE | CheckSetViewAngleType | view_angle_type |
| 0x40df | 0 |  | CheckSetGainUpLongFlashMode | LongFlashMode |
| 0x40e0 | 0 |  | CheckSetIrisDial | us_iris_dial_no, uc_iris_dial_enable, uc_iris_dial_backup |
| 0x40e1 | 0 | SET_STILL_EE_FRAME_RATE_MODE | CheckSetStillEeFrameRateMode | ee_frate_mode_req |
| 0x40e2 | 0 |  | CheckSetHyperGainMode | HyperGainMode |
| 0x40e3 | 0 |  | CheckSetSilentShutterMode | SilentShutterMode |
| 0x40e4 | 0 |  | CheckSetAfAreaPointCtrl | af_area_point_ctrl |
| 0x40e5 | 0 |  | CheckSetStillAFSensibility | still_af_sensibility |
| 0x40e6 | 0 |  | CheckSetPushAutoFocusMode | push_auto_focus_mode |
| 0x40e7 | 0 |  | CheckSetStepZoomMode | stepzoom_ring_mode |
| 0x40e8 | 0 |  | CheckSetPreAf | pre_af |
| 0x40e9 | 0 |  | CheckSetFocusInfinity | focus_infinity |
| 0x40ea | 0 | SET_MOVIE_AF_DRIVE_SPEED | CheckSetMovieAfDriveSpeed | movie_af_drive_speed |
| 0x40eb | 0 | SET_EE_FRAME_RATE_MODE_BY_HDMI | CheckSetEeFrameRateMode_HDMI | ee_frate_mode_by_hdmi |
| 0x40ec | 0 | SET_EE_FRAME_RATE_MODE_BY_EVF | CheckSetEeFrameRateMode_EVF | ee_frate_mode_by_evf |
| 0x40ed | 0 | SET_FORCE_CAP_LEVEL_CONTROL | CheckSetForceCapLevelControl | ForceCapLevelOn |
| 0x40ee | 0 | SET_FORCE_CAP_LEVEL | CheckSetForceCapLevel | us_ForceCapLevel |
| 0x40ef | 0 | SET_FORCE_CAP_LEVEL_ID | CheckSetForceCapLevelID | us_ForceCapLevelID |
| 0x40f0 | 0 | EX_GAMMA_TABLE_CONTROL | CheckSetExGammaTableControl | ExGammaTableOn, PictureEffectGammaForceOFF, ul_ExGammaTablePointer |
| 0x40f1 | 0 | SET_PICTURE_CONTROL_EV_SHIFT | CheckSetPictureControlEvShift | ss_PictureControlEVShiftCont |
| 0x40f2 | 0 |  | CheckSetColorDepth | ColorDepthRed, ColorDepthGreen, ColorDepthBlue, ColorDepthCyan, ColorDepthMagenta, ColorDepthYellow |
| 0x40f3 | 0 |  | CheckSetRGBMatrix | ss_RGBMatrixRR, ss_RGBMatrixRG, ss_RGBMatrixRB, ss_RGBMatrixGR, ss_RGBMatrixGG, ss_RGBMatrixGB, ss_RGBMatrixBR, ss_RGBMatrixBG, ss_RGBMatrixBB, RGBMatrixSW |
| 0x40f4 | 0 | SET_SHARPNESS_GAIN | CheckSetSharpnessGain | sc_Sharpness_gain, ColorGradingSW |
| 0x40f5 | 0 | SET_INTERNAL_FACE_DETECTION_MODE | CheckSetInternalFaceDetectionMode | face_det_on_internal |
| 0x40f6 | 0 |  |  |  |
| 0x40f7 | 0 | SET_PROCOLOR_MODE | CheckSetProcolorMode | procolor_mode |
| 0x40f8 | 0 |  |  |  |
| 0x40f9 | 0 | SET_EXT_VIDEOLIGHT_STATUS | CheckSetExtVideoLightStatus | extVideoLightStatus |
| 0x40fa | 0 | SET_EXT_VIDEOLIGHT_MODE | CheckSetExtVideoLightMode | extVideoLightMode |
| 0x40fb | 0 |  | CheckSetS1SteadyShotMode | en_s1_steady_shot_mode |
| 0x40fc | 0 |  | CheckSetRingZoomDirection | ring_zoom_direction |
| 0x40fd | 0 | SET_MOTION_SHOT_MODE | CheckSetMotionShotMode | motion_shot_mode |
| 0x40fe | 0 | SET_MR_PROFILE_LOAD |  |  |
| 0x40ff | 0 | SET_MR_PROFILE_SAVE |  |  |
| 0x4100 | 0 |  | CheckSetSteadyShotAdvancedStill | steadyshot_info, steadyshot_body_axis, us_steadyshot_focal_length, steadyshot_info_still, steadyshot_body_axis_still, us_steadyshot_focal_length_still |
| 0x4101 | 0 |  | CheckSetSteadyShotAdvancedMovie | steadyshot_info, steadyshot_body_axis, us_steadyshot_focal_length, steadyshot_info_movie, steadyshot_body_axis_movie, us_steadyshot_focal_length_movie |
| 0x4102 | 0 |  |  |  |
| 0x4103 | 1 | SET_RING_ZOOM_MODE |  |  |
| 0x4104 | 0 | SET_ISO_AUTO_MIN_SHUT_SPEED | CheckSetIsoAutoMinShutSpeed | isoAutoMinShutSpeedMode, ul_IsoAutoMinShutSpeedDenom, us_IsoAutoMinShutSpeedNumer |
| 0x4105 | 0 | SET_SHUTTER_TYPE | CheckSetShutterType | shutterType |
| 0x4106 | 0 | SET_STFM | CheckSetSTFMode | STFMode, STFLevel |
| 0x4107 | 0 |  |  |  |
| 0x4108 | 0 |  |  |  |
| 0x4109 | 0 | SET_MOVIE_EE_INIT |  |  |
| 0x410a | 0 | SET_POWER_STATUS | CheckSetPowerStatus | PowerStatus |
| 0x410b | 0 | SET_VOLPF_MODE | CheckSetVOLPFMode | uc_VOLPFMode |
| 0x410c | 0 | SET_EXPAND_FOCUS_AF_MODE |  |  |
| 0x410d | 0 | SET_STILL_HI_SPEED_EE_FRAME_RATE_MODE | CheckSetStillHiSpeedEeFrameRateMode | ee_frate_mode_req_hi_speed |
| 0x410e | 0 | SET_VIGNETTING_PREVENTION | CheckSetVignettingPrevention | uc_VignettingPrevention |
| 0x410f | 0 | SET_CAP_AE_SMOOTHING | CheckSetCapAeSmoothing | uc_CapAESmoothingEnable |
| 0x4110 | 0 |  | CheckSetRingFocusDirection | ring_focus_direction |
| 0x4111 | 0 | SET_ZOOM_ASSIST_RANGE |  |  |
| 0x4112 | 0 | SET_ZOOM_ASSIST_ZOOM_MODE |  |  |
| 0x4113 | 0 | SET_ZOOM_ASSIST_CANCEL |  |  |
| 0x4114 | 0 | SET_SET_STEADYSHOT_HIGH |  |  |
| 0x4115 | 0 | SET_SET_STANDARD_EXPOSURE_STEP | CheckSetStandardExposureSetting | StdExposureStep, StdExposureShiftMulti, StdExposureShiftCenter, StdExposureShiftSpot, StdExposureShiftHighlight, StdExposureShiftAverage |
| 0x4116 | 0 | SET_FLICKER_MODE |  |  |
| 0x4117 | 1 | SET_STEPFOCUS |  |  |
| 0x4119 | 0 | PUSH_MR_STATUS |  |  |
| 0x411a | 0 | SET_INTERNAL_FC_FACE_DETECTION_MODE | CheckSetInternalFcFaceDetectionMode | face_det_on_fc_internal |
| 0x411b | 0 |  |  |  |
| 0x411d | 0 | SET_STREAMING_FORMAT |  |  |
| 0x411e | 0 |  |  |  |
| 0x411f | 1 | SET_PFSETTING |  |  |
| 0x4120 | 0 | SET_ELEC_CAPTURE_START_BLACKOUT |  |  |
| 0x4121 | 0 |  | CheckSetMovieAFLockOnRange | movie_af_lock_on_range_level |
| 0x4122 | 0 |  | CheckSetMovieAFRefocusPoint | RefocusPoint_X, RefocusPoint_Y |
| 0x4123 | 0 | SLOW_AND_QUICK_MODE |  |  |
| 0x4124 | 0 | FOCUS_RANGE_LIMITER |  |  |
| 0x4125 | 0 | SET_FACE_AF_MODE |  |  |
| 0x4126 | 0 | SET_FACE_AE_MODE |  |  |
| 0x4127 | 0 | SET_FACE_FRAME_MODE |  |  |
| 0x4128 | 0 | SET_AF_AREA_AUTO_CLEAR_MODE |  |  |
| 0x4129 | 0 | SET_FACE_RECORD_PRIORITY_MODE |  |  |
| 0x412a | 0 | SET_FACE_DETECTION_REGARDLESS_OF_MENU_MODE |  |  |
| 0x412b | 0 |  |  |  |
| 0x412c | 0 |  |  |  |
| 0x412d | 0 | SET_LENS_POWER_FOCUS_FUNCTION |  |  |
| 0x412e | 0 | SET_AF_PRIORITY_IRIS_DRIVE_MODE | CheckAfPriorityIrisDriveMode | af_priority_iris_drive_mode |
| 0x412f | 0 | SET_DETECTION_TARGET_MODE |  |  |
| 0x4130 | 0 | SET_ANIMAL_EYE_FRAME_MODE |  |  |
| 0x4131 | 0 |  |  |  |
| 0x4132 | 0 |  |  |  |
| 0x4133 | 0 | SET_INTERVAL_REC_EXEC_STATE | CheckSetIntervalRecExecState | interval_rec_exec_state |
| 0x4134 | 0 | PID_SET_EYE_AF_MODE |  |  |
| 0x4135 | 0 | PID_SET_EXT_FLASH_BACKLIGHT |  |  |
| 0x4136 | 0 | PID_SET_EXT_FLASH_WL_CHSET |  |  |
| 0x4137 | 0 | PID_SET_EXT_FLASH_OPTWL_CHSET |  |  |
| 0x4138 | 0 | PID_SET_EXT_FLASH_BEEP |  |  |
| 0x4139 | 0 | PID_SET_EXT_FLASH_METER_FEET_DISP |  |  |
| 0x413a | 0 | PID_SET_EXT_FLASH_POWERSAVE |  |  |
| 0x413b | 0 | PID_SET_EXT_FLASH_WL_POWERSAVE |  |  |
| 0x413c | 0 | PID_SET_EXT_FLASH_VERSION_DISP |  |  |
| 0x413f | 0 | PID_SET_EXT_FLASH_DISTRIBUT |  |  |
| 0x4140 | 0 | PID_SET_EXT_FLASH_LIGHTMODE |  |  |
| 0x4141 | 0 | PID_SET_EXT_FLASH_LIGHTMODE_LEVEL |  |  |
| 0x4142 | 0 | PID_SET_EXT_MEMORY_REGIST |  |  |
| 0x4143 | 0 | PID_SET_EXT_MEMORY_RECALL |  |  |
| 0x4144 | 0 | PID_SET_EXT_FLASH_AFLED_ASSIST |  |  |
| 0x4145 | 0 | PID_SET_EXT_FLASH_BATTERY_CHARGE_SET |  |  |
| 0x4146 | 0 | PID_SET_EXT_FLASH_TEST_FLASH |  |  |
| 0x4147 | 0 | PID_SET_EXT_FLASH_TTL_LEVEL_MEMORY |  |  |
| 0x4148 | 0 | PID_SET_EXT_FLASH_EVSTEP |  |  |
| 0x4149 | 0 | PID_SET_EXT_FLASH_WL_SELECT |  |  |
| 0x414a | 0 | PID_SET_EXT_FLASH_RCV_SET_DISP |  |  |
| 0x414b | 0 | PID_SET_EXT_FLASH_RCV_GROUP_SET |  |  |
| 0x414c | 0 | PID_SET_EXT_FLASH_RCV_ZOOM_SET |  |  |
| 0x414d | 0 | PID_SET_EXT_FLASH_REMOTE_RELEASE |  |  |
| 0x414e | 0 | PID_SET_EXT_FLASH_FLASH_WITH_REMOTE_RELEASE |  |  |
| 0x414f | 0 | PID_SET_EXT_FLASH_PAIRED_DEVICE_DISP |  |  |
| 0x4150 | 0 | PID_SET_EXT_FLASH_PAIRED_DEVICE_DELETE |  |  |
| 0x4151 | 0 | PID_SET_EXT_FLASH_WL_READY_LAMP |  |  |
| 0x4152 | 0 | PID_SET_EXT_FLASH_HSS |  |  |
| 0x4153 | 0 | PID_SET_EXT_FLASH_ZOOM |  |  |
| 0x4154 | 0 | PID_SET_EXT_FLASH_MANUAL_LEVEL |  |  |
| 0x4155 | 0 | PID_SET_EXT_FLASH_MANUAL_LEVEL_GROUP |  |  |
| 0x4156 | 0 | PID_SET_EXT_FLASH_SELFFLASH |  |  |
| 0x4157 | 0 | PID_SET_EXT_FLASH_MODE |  |  |
| 0x4158 | 0 | PID_SET_EXT_FLASH_MODE_GROUP |  |  |
| 0x4159 | 0 | PID_SET_EXT_FLASH_WL_MODE |  |  |
| 0x415a | 0 | PID_SET_EXT_FLASH_EVSHIFT |  |  |
| 0x415b | 0 | PID_SET_EXT_FLASH_EVSHIFT_GROUP |  |  |
| 0x415c | 0 | PID_SET_EXT_FLASH_EVSHIFT_GROUP_ALL |  |  |
| 0x415d | 0 | PID_SET_EXT_FLASH_WL_RATIO_ON |  |  |
| 0x415e | 0 | PID_SET_EXT_FLASH_WL_RATIO_VALUE |  |  |
| 0x415f | 0 | PID_SET_EXT_FLASH_OPTWL_RATIO_VALUE |  |  |
| 0x4160 | 0 | PID_SET_EXT_FLASH_MULTI_FREQUENCY |  |  |
| 0x4161 | 0 | PID_SET_EXT_FLASH_MULTI_TIMES |  |  |
