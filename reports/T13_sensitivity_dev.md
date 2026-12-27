# T13 sensitivity on development clips

Development comparison of checks S0 to S5 on 40 re-tilted T12 clips (39 correct flights, 39 eligible clips). Rule: `configs/t13_sensitivity_prereg.yaml`.

Correct flights have at least 24 frames, at least 2 degrees of lean spread, are not still pictures, and follow their heading within 15 degrees. Eligible clips are the same without the heading check.

Sizes are tilt errors at the peak, in degrees. All rates use left-one-path-out decisions; intervals are 95% from 5000 path resamples (seed 1).

## Tool check

Median gain of zero-size versions against untouched clips: reader 0.824 vs 0.916 (shift -0.092); camera 0.966 vs 0.951 (shift +0.015). Limit 0.05; pass: False.

Cause test quoted from `results/t13/crop_cause.json`:

```json
{
 "description": "crop_only (safe_crop cut only, no blur, no warp) against zero_0 and orig on the same clips, for reader inputs center and whole, per model",
 "job": "dev",
 "selection": {
  "source": "data/t13/jobs/dev_read.json",
  "rule": "first 6 solarwm and first 4 sana by list order; interleaved alternately starting with solarwm",
  "order": [
   {
    "model": "solarwm",
    "tag": "t12f_own_s42",
    "clip_id": "accel_brake_15__S1"
   },
   {
    "model": "sana",
    "tag": "t12f_sana_s42",
    "clip_id": "accel_brake_15__S1"
   },
   {
    "model": "solarwm",
    "tag": "t12f_own_s42",
    "clip_id": "accel_brake_18__S1"
   },
   {
    "model": "sana",
    "tag": "t12f_sana_s42",
    "clip_id": "accel_brake_18__S1"
   },
   {
    "model": "solarwm",
    "tag": "t12f_own_s42",
    "clip_id": "accel_brake_20__S1"
   },
   {
    "model": "sana",
    "tag": "t12f_sana_s42",
    "clip_id": "arc_10__S1"
   },
   {
    "model": "solarwm",
    "tag": "t12f_own_s42",
    "clip_id": "arc_10__S1"
   },
   {
    "model": "sana",
    "tag": "t12f_sana_s42",
    "clip_id": "arc_12__S1"
   },
   {
    "model": "solarwm",
    "tag": "t12f_own_s42",
    "clip_id": "arc_12__S1"
   },
   {
    "model": "solarwm",
    "tag": "t12f_own_s42",
    "clip_id": "arc_14__S1"
   }
  ],
  "models": {
   "sana": [
    "accel_brake_15__S1",
    "accel_brake_18__S1",
    "arc_10__S1",
    "arc_12__S1"
   ],
   "solarwm": [
    "accel_brake_15__S1",
    "accel_brake_18__S1",
    "accel_brake_20__S1",
    "arc_10__S1",
    "arc_12__S1",
    "arc_14__S1"
   ]
  }
 },
 "scoring": {
  "score": "experiments.t3_common.score",
  "reader_lean": "experiments.t13_score.reader_leans (GeoCalib gravity -> depicted_lean_from_gravity, R_CB=camera_to_body_pitched(0))",
  "lean_req_key": "solarwm__<path>__lean_req",
  "tilt_req_key": "solarwm__<path>__tilt_req",
  "gain_definition": "signal-weighted tilt gain of score(lean_req, reader, tilt_req)",
  "limit_abs_median_diff": 0.05
 },
 "levels": {
  "crop_only": "frames cut to safe_crop(w,h,f_px); no Gaussian blur, no warp",
  "zero_0": "src/depicted/retilt.py zero-size level (blur + warp + centered safe_crop)",
  "orig": "untouched clip frames"
 },
 "per_clip": [
  {
   "model": "solarwm",
   "tag": "t12f_own_s42",
   "clip_id": "accel_brake_15__S1",
   "path": "accel_brake_15",
   "gains": {
    "crop_only": {
     "center": 0.9468694800313532,
     "whole": 0.7838113304094794
    },
    "zero_0": {
     "center": 1.0739708322665533,
     "whole": 0.805102066745196
    },
    "orig": {
     "center": 1.0724532989584905,
     "whole": 0.6482699589545997
    }
   },
   "diff_vs_zero_0": {
    "center": -0.12710135223520014,
    "whole": -0.021290736335716653
   },
   "abs_diff_vs_zero_0": {
    "center": 0.12710135223520014,
    "whole": 0.021290736335716653
   },
   "diff_vs_orig": {
    "center": -0.12558381892713733,
    "whole": 0.13554137145487966
   },
   "abs_diff_vs_orig": {
    "center": 0.12558381892713733,
    "whole": 0.13554137145487966
   }
  },
  {
   "model": "sana",
   "tag": "t12f_sana_s42",
   "clip_id": "accel_brake_15__S1",
   "path": "accel_brake_15",
   "gains": {
    "crop_only": {
     "center": 0.9137598373224833,
     "whole": 0.6100265038693684
    },
    "zero_0": {
     "center": 0.9072583509697644,
     "whole": 0.6362449719918943
    },
    "orig": {
     "center": 0.7078761641233625,
     "whole": 0.6745008361352001
    }
   },
   "diff_vs_zero_0": {
    "center": 0.006501486352718966,
    "whole": -0.02621846812252593
   },
   "abs_diff_vs_zero_0": {
    "center": 0.006501486352718966,
    "whole": 0.02621846812252593
   },
   "diff_vs_orig": {
    "center": 0.20588367319912082,
    "whole": -0.06447433226583166
   },
   "abs_diff_vs_orig": {
    "center": 0.20588367319912082,
    "whole": 0.06447433226583166
   }
  },
  {
   "model": "solarwm",
   "tag": "t12f_own_s42",
   "clip_id": "accel_brake_18__S1",
   "path": "accel_brake_18",
   "gains": {
    "crop_only": {
     "center": 1.0380624278676902,
     "whole": 0.6435338367997058
    },
    "zero_0": {
     "center": 1.059406696501023,
     "whole": 0.6892012126380899
    },
    "orig": {
     "center": 0.9776929876403172,
     "whole": 0.646260345893112
    }
   },
   "diff_vs_zero_0": {
    "center": -0.02134426863333272,
    "whole": -0.045667375838384094
   },
   "abs_diff_vs_zero_0": {
    "center": 0.02134426863333272,
    "whole": 0.045667375838384094
   },
   "diff_vs_orig": {
    "center": 0.060369440227373006,
    "whole": -0.0027265090934062153
   },
   "abs_diff_vs_orig": {
    "center": 0.060369440227373006,
    "whole": 0.0027265090934062153
   }
  },
  {
   "model": "sana",
   "tag": "t12f_sana_s42",
   "clip_id": "accel_brake_18__S1",
   "path": "accel_brake_18",
   "gains": {
    "crop_only": {
     "center": 0.9903064245804775,
     "whole": 0.5746186538742679
    },
    "zero_0": {
     "center": 0.9834434609057088,
     "whole": 0.6484695202184696
    },
    "orig": {
     "center": 0.724630180635564,
     "whole": 0.7255230152914942
    }
   },
   "diff_vs_zero_0": {
    "center": 0.006862963674768685,
    "whole": -0.07385086634420168
   },
   "abs_diff_vs_zero_0": {
    "center": 0.006862963674768685,
    "whole": 0.07385086634420168
   },
   "diff_vs_orig": {
    "center": 0.2656762439449135,
    "whole": -0.1509043614172263
   },
   "abs_diff_vs_orig": {
    "center": 0.2656762439449135,
    "whole": 0.1509043614172263
   }
  },
  {
   "model": "solarwm",
   "tag": "t12f_own_s42",
   "clip_id": "accel_brake_20__S1",
   "path": "accel_brake_20",
   "gains": {
    "crop_only": {
     "center": 0.9227765297097599,
     "whole": 0.7199233236339533
    },
    "zero_0": {
     "center": 0.9579937075520509,
     "whole": 0.7446096533222318
    },
    "orig": {
     "center": 0.919059725785805,
     "whole": 0.7405674990229862
    }
   },
   "diff_vs_zero_0": {
    "center": -0.03521717784229106,
    "whole": -0.024686329688278552
   },
   "abs_diff_vs_zero_0": {
    "center": 0.03521717784229106,
    "whole": 0.024686329688278552
   },
   "diff_vs_orig": {
    "center": 0.0037168039239549033,
    "whole": -0.02064417538903296
   },
   "abs_diff_vs_orig": {
    "center": 0.0037168039239549033,
    "whole": 0.02064417538903296
   }
  },
  {
   "model": "sana",
   "tag": "t12f_sana_s42",
   "clip_id": "arc_10__S1",
   "path": "arc_10",
   "gains": {
    "crop_only": {
     "center": 0.9482357484233523,
     "whole": 0.4223257508348404
    },
    "zero_0": {
     "center": 1.117535787508642,
     "whole": 0.5073761616347177
    },
    "orig": {
     "center": 0.7359670166546008,
     "whole": 0.5822837408455466
    }
   },
   "diff_vs_zero_0": {
    "center": -0.16930003908528968,
    "whole": -0.08505041079987724
   },
   "abs_diff_vs_zero_0": {
    "center": 0.16930003908528968,
    "whole": 0.08505041079987724
   },
   "diff_vs_orig": {
    "center": 0.2122687317687515,
    "whole": -0.15995799001070615
   },
   "abs_diff_vs_orig": {
    "center": 0.2122687317687515,
    "whole": 0.15995799001070615
   }
  },
  {
   "model": "solarwm",
   "tag": "t12f_own_s42",
   "clip_id": "arc_10__S1",
   "path": "arc_10",
   "gains": {
    "crop_only": {
     "center": 0.5020448542829986,
     "whole": 0.3877574988632717
    },
    "zero_0": {
     "center": 0.4788629072769512,
     "whole": 0.38653727634428303
    },
    "orig": {
     "center": 0.34353845487682566,
     "whole": 0.36747679991574794
    }
   },
   "diff_vs_zero_0": {
    "center": 0.02318194700604742,
    "whole": 0.0012202225189886784
   },
   "abs_diff_vs_zero_0": {
    "center": 0.02318194700604742,
    "whole": 0.0012202225189886784
   },
   "diff_vs_orig": {
    "center": 0.15850639940617295,
    "whole": 0.020280698947523768
   },
   "abs_diff_vs_orig": {
    "center": 0.15850639940617295,
    "whole": 0.020280698947523768
   }
  },
  {
   "model": "sana",
   "tag": "t12f_sana_s42",
   "clip_id": "arc_12__S1",
   "path": "arc_12",
   "gains": {
    "crop_only": {
     "center": 0.9025476148901223,
     "whole": 0.5262705260915191
    },
    "zero_0": {
     "center": 1.0377069438339734,
     "whole": 0.6185530784749552
    },
    "orig": {
     "center": 0.903115482154186,
     "whole": 0.8030471202988052
    }
   },
   "diff_vs_zero_0": {
    "center": -0.1351593289438512,
    "whole": -0.09228255238343608
   },
   "abs_diff_vs_zero_0": {
    "center": 0.1351593289438512,
    "whole": 0.09228255238343608
   },
   "diff_vs_orig": {
    "center": -0.0005678672640637705,
    "whole": -0.27677659420728606
   },
   "abs_diff_vs_orig": {
    "center": 0.0005678672640637705,
    "whole": 0.27677659420728606
   }
  },
  {
   "model": "solarwm",
   "tag": "t12f_own_s42",
   "clip_id": "arc_12__S1",
   "path": "arc_12",
   "gains": {
    "crop_only": {
     "center": 0.7679488929377075,
     "whole": 0.8299721444198145
    },
    "zero_0": {
     "center": 0.6334808182330935,
     "whole": 0.8384362467762165
    },
    "orig": {
     "center": 1.113289167666171,
     "whole": 1.0256368936489006
    }
   },
   "diff_vs_zero_0": {
    "center": 0.13446807470461397,
    "whole": -0.008464102356402048
   },
   "abs_diff_vs_zero_0": {
    "center": 0.13446807470461397,
    "whole": 0.008464102356402048
   },
   "diff_vs_orig": {
    "center": -0.3453402747284634,
    "whole": -0.19566474922908617
   },
   "abs_diff_vs_orig": {
    "center": 0.3453402747284634,
    "whole": 0.19566474922908617
   }
  },
  {
   "model": "solarwm",
   "tag": "t12f_own_s42",
   "clip_id": "arc_14__S1",
   "path": "arc_14",
   "gains": {
    "crop_only": {
     "center": 0.7152905442925498,
     "whole": 0.820178983298605
    },
    "zero_0": {
     "center": 0.6338063876559901,
     "whole": 0.8214684665401829
    },
    "orig": {
     "center": 1.1655783686975176,
     "whole": 1.0549516836827886
    }
   },
   "diff_vs_zero_0": {
    "center": 0.08148415663655972,
    "whole": -0.00128948324157796
   },
   "abs_diff_vs_zero_0": {
    "center": 0.08148415663655972,
    "whole": 0.00128948324157796
   },
   "diff_vs_orig": {
    "center": -0.45028782440496784,
    "whole": -0.23477270038418363
   },
   "abs_diff_vs_orig": {
    "center": 0.45028782440496784,
    "whole": 0.23477270038418363
   }
  }
 ],
 "per_model": {
  "sana": {
   "n_clips": 4,
   "inputs": {
    "center": {
     "median_gain": {
      "crop_only": 0.9309977928729178,
      "zero_0": 1.010575202369841,
      "orig": 0.7302985986450824
     },
     "median_diff": {
      "crop_only_minus_zero_0": -0.06432892129556611,
      "crop_only_minus_orig": 0.20907620248393616
     },
     "median_abs_diff": {
      "crop_only_minus_zero_0": 0.07101114630930994,
      "crop_only_minus_orig": 0.20907620248393616
     },
     "difference_of_medians": {
      "crop_only_minus_zero_0": -0.07957740949692327,
      "crop_only_minus_orig": 0.20069919422783544
     },
     "within_limit_vs_zero_0": false,
     "within_limit_vs_orig": false,
     "per_clip_gain": {
      "crop_only": [
       0.9137598373224833,
       0.9903064245804775,
       0.9482357484233523,
       0.9025476148901223
      ],
      "zero_0": [
       0.9072583509697644,
       0.9834434609057088,
       1.117535787508642,
       1.0377069438339734
      ],
      "orig": [
       0.7078761641233625,
       0.724630180635564,
       0.7359670166546008,
       0.903115482154186
      ]
     }
    },
    "whole": {
     "median_gain": {
      "crop_only": 0.5504445899828936,
      "zero_0": 0.6273990252334247,
      "orig": 0.7000119257133471
     },
     "median_diff": {
      "crop_only_minus_zero_0": -0.07945063857203946,
      "crop_only_minus_orig": -0.15543117571396622
     },
     "median_abs_diff": {
      "crop_only_minus_zero_0": 0.07945063857203946,
      "crop_only_minus_orig": 0.15543117571396622
     },
     "difference_of_medians": {
      "crop_only_minus_zero_0": -0.07695443525053114,
      "crop_only_minus_orig": -0.14956733573045355
     },
     "within_limit_vs_zero_0": false,
     "within_limit_vs_orig": false,
     "per_clip_gain": {
      "crop_only": [
       0.6100265038693684,
       0.5746186538742679,
       0.4223257508348404,
       0.5262705260915191
      ],
      "zero_0": [
       0.6362449719918943,
       0.6484695202184696,
       0.5073761616347177,
       0.6185530784749552
      ],
      "orig": [
       0.6745008361352001,
       0.7255230152914942,
       0.5822837408455466,
       0.8030471202988052
      ]
     }
    }
   }
  },
  "solarwm": {
   "n_clips": 6,
   "inputs": {
    "center": {
     "median_gain": {
      "crop_only": 0.8453627113237336,
      "zero_0": 0.7959000476040206,
      "orig": 1.0250731432994038
     },
     "median_diff": {
      "crop_only_minus_zero_0": 0.0009188391863573508,
      "crop_only_minus_orig": -0.06093350750159121
     },
     "median_abs_diff": {
      "crop_only_minus_zero_0": 0.05835066723942539,
      "crop_only_minus_orig": 0.14204510916665514
     },
     "difference_of_medians": {
      "crop_only_minus_zero_0": 0.049462663719713085,
      "crop_only_minus_orig": -0.17971043197567016
     },
     "within_limit_vs_zero_0": true,
     "within_limit_vs_orig": false,
     "per_clip_gain": {
      "crop_only": [
       0.9468694800313532,
       1.0380624278676902,
       0.9227765297097599,
       0.5020448542829986,
       0.7679488929377075,
       0.7152905442925498
      ],
      "zero_0": [
       1.0739708322665533,
       1.059406696501023,
       0.9579937075520509,
       0.4788629072769512,
       0.6334808182330935,
       0.6338063876559901
      ],
      "orig": [
       1.0724532989584905,
       0.9776929876403172,
       0.919059725785805,
       0.34353845487682566,
       1.113289167666171,
       1.1655783686975176
      ]
     }
    },
    "whole": {
     "median_gain": {
      "crop_only": 0.7518673270217163,
      "zero_0": 0.7748558600337139,
      "orig": 0.694418728988793
     },
     "median_diff": {
      "crop_only_minus_zero_0": -0.01487741934605935,
      "crop_only_minus_orig": -0.011685342241219587
     },
     "median_abs_diff": {
      "crop_only_minus_zero_0": 0.01487741934605935,
      "crop_only_minus_orig": 0.07809277342195631
     },
     "difference_of_medians": {
      "crop_only_minus_zero_0": -0.022988533011997547,
      "crop_only_minus_orig": 0.05744859803292335
     },
     "within_limit_vs_zero_0": true,
     "within_limit_vs_orig": true,
     "per_clip_gain": {
      "crop_only": [
       0.7838113304094794,
       0.6435338367997058,
       0.7199233236339533,
       0.3877574988632717,
       0.8299721444198145,
       0.820178983298605
      ],
      "zero_0": [
       0.805102066745196,
       0.6892012126380899,
       0.7446096533222318,
       0.38653727634428303,
       0.8384362467762165,
       0.8214684665401829
      ],
      "orig": [
       0.6482699589545997,
       0.646260345893112,
       0.7405674990229862,
       0.36747679991574794,
       1.0256368936489006,
       1.0549516836827886
      ]
     }
    }
   }
  }
 },
 "overall": {
  "n_clips": 10,
  "inputs": {
   "center": {
    "median_gain": {
     "crop_only": 0.9182681835161216,
     "zero_0": 0.9707185842288799,
     "orig": 0.9110876039699956
    },
    "median_diff": {
     "crop_only_minus_zero_0": -0.007421391140306877,
     "crop_only_minus_orig": 0.032043122075663955
    },
    "median_abs_diff": {
     "crop_only_minus_zero_0": 0.05835066723942539,
     "crop_only_minus_orig": 0.18219503630264688
    },
    "difference_of_medians": {
     "crop_only_minus_zero_0": -0.052450400712758305,
     "crop_only_minus_orig": 0.0071805795461260535
    },
    "within_limit_vs_zero_0": true,
    "within_limit_vs_orig": true,
    "per_clip_gain": {
     "crop_only": [
      0.9468694800313532,
      0.9137598373224833,
      1.0380624278676902,
      0.9903064245804775,
      0.9227765297097599,
      0.9482357484233523,
      0.5020448542829986,
      0.9025476148901223,
      0.7679488929377075,
      0.7152905442925498
     ],
     "zero_0": [
      1.0739708322665533,
      0.9072583509697644,
      1.059406696501023,
      0.9834434609057088,
      0.9579937075520509,
      1.117535787508642,
      0.4788629072769512,
      1.0377069438339734,
      0.6334808182330935,
      0.6338063876559901
     ],
     "orig": [
      1.0724532989584905,
      0.7078761641233625,
      0.9776929876403172,
      0.724630180635564,
      0.919059725785805,
      0.7359670166546008,
      0.34353845487682566,
      0.903115482154186,
      1.113289167666171,
      1.1655783686975176
     ]
    }
   },
   "whole": {
    "median_gain": {
     "crop_only": 0.626780170334537,
     "zero_0": 0.6688353664282798,
     "orig": 0.7000119257133471
    },
    "median_diff": {
     "crop_only_minus_zero_0": -0.02545239890540224,
     "crop_only_minus_orig": -0.10768934684152898
    },
    "median_abs_diff": {
     "crop_only_minus_zero_0": 0.02545239890540224,
     "crop_only_minus_orig": 0.14322286643605298
    },
    "difference_of_medians": {
     "crop_only_minus_zero_0": -0.04205519609374275,
     "crop_only_minus_orig": -0.0732317553788101
    },
    "within_limit_vs_zero_0": true,
    "within_limit_vs_orig": false,
    "per_clip_gain": {
     "crop_only": [
      0.7838113304094794,
      0.6100265038693684,
      0.6435338367997058,
      0.5746186538742679,
      0.7199233236339533,
      0.4223257508348404,
      0.3877574988632717,
      0.5262705260915191,
      0.8299721444198145,
      0.820178983298605
     ],
     "zero_0": [
      0.805102066745196,
      0.6362449719918943,
      0.6892012126380899,
      0.6484695202184696,
      0.7446096533222318,
      0.5073761616347177,
      0.38653727634428303,
      0.6185530784749552,
      0.8384362467762165,
      0.8214684665401829
     ],
     "orig": [
      0.6482699589545997,
      0.6745008361352001,
      0.646260345893112,
      0.7255230152914942,
      0.7405674990229862,
      0.5822837408455466,
      0.36747679991574794,
      0.8030471202988052,
      1.0256368936489006,
      1.0549516836827886
     ]
    }
   }
  }
 }
}
```

## Reader input

Standard deviation of reader gain on zero-size correct flights (39 clips): center 0.318, whole 0.174, mirror 0.174. Fixed to whole by amendment 1; smallest-standard-deviation choice: whole.

## Checks

The first table of each check uses correct flights of both models together; then each model alone and all eligible clips beside it.

### S0: centre reader gain within 0.5 to 1.5 (limits fixed)

False rejections on untouched clips (level orig, centre crop, fixed S0 limits): all 1/39 (2.6%); medium 1/27 (3.7%); steep 0/12 (0.0%); SolarWM 1/24 (4.2%); SANA-WM 0/15 (0.0%); all eligible 1/39 (2.6%).

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 6/27 (22.2%) | 6/27 (22.2%) | 5/27 (18.5%) | 12/27 (44.4%) | Over 10 |
| steep | 0/12 (0.0%) | 0/12 (0.0%) | 1/12 (8.3%) | 4/12 (33.3%) | Over 10 |
| all | 6/39 (15.4%) | 6/39 (15.4%) | 6/39 (15.4%) | 16/39 (41.0%) | Over 10 |

All eligible clips (without the heading condition):

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 6/27 (22.2%) | 6/27 (22.2%) | 5/27 (18.5%) | 12/27 (44.4%) | Over 10 |
| steep | 0/12 (0.0%) | 0/12 (0.0%) | 1/12 (8.3%) | 4/12 (33.3%) | Over 10 |
| all | 6/39 (15.4%) | 6/39 (15.4%) | 6/39 (15.4%) | 16/39 (41.0%) | Over 10 |

Each model alone (correct flights, all required tilts):

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| SolarWM | 6/24 (25.0%) | 6/24 (25.0%) | 6/24 (25.0%) | 9/24 (37.5%) | Over 10 |
| SANA-WM | 0/15 (0.0%) | 0/15 (0.0%) | 0/15 (0.0%) | 7/15 (46.7%) | Over 10 |

### S1: camera-motion gain

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 2/27 (7.4%) | 2/27 (7.4%) | 4/27 (14.8%) | 22/27 (81.5%) | 9.9 |
| steep | 0/12 (0.0%) | 1/12 (8.3%) | 1/12 (8.3%) | 7/12 (58.3%) | Over 10 |
| all | 2/39 (5.1%) | 3/39 (7.7%) | 5/39 (12.8%) | 29/39 (74.4%) | Over 10 |

All eligible clips (without the heading condition):

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 2/27 (7.4%) | 2/27 (7.4%) | 4/27 (14.8%) | 22/27 (81.5%) | 9.9 |
| steep | 0/12 (0.0%) | 1/12 (8.3%) | 1/12 (8.3%) | 7/12 (58.3%) | Over 10 |
| all | 2/39 (5.1%) | 3/39 (7.7%) | 5/39 (12.8%) | 29/39 (74.4%) | Over 10 |

Each model alone (correct flights, all required tilts):

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| SolarWM | 2/24 (8.3%) | 2/24 (8.3%) | 2/24 (8.3%) | 16/24 (66.7%) | Over 10 |
| SANA-WM | 0/15 (0.0%) | 1/15 (6.7%) | 3/15 (20.0%) | 13/15 (86.7%) | 9.5 |

### S2: reader and camera gain blended by their variance weight

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 2/27 (7.4%) | 3/27 (11.1%) | 7/27 (25.9%) | 21/27 (77.8%) | Over 10 |
| steep | 0/12 (0.0%) | 0/12 (0.0%) | 3/12 (25.0%) | 8/12 (66.7%) | Over 10 |
| all | 2/39 (5.1%) | 3/39 (7.7%) | 10/39 (25.6%) | 29/39 (74.4%) | Over 10 |

All eligible clips (without the heading condition):

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 2/27 (7.4%) | 3/27 (11.1%) | 7/27 (25.9%) | 21/27 (77.8%) | Over 10 |
| steep | 0/12 (0.0%) | 0/12 (0.0%) | 3/12 (25.0%) | 8/12 (66.7%) | Over 10 |
| all | 2/39 (5.1%) | 3/39 (7.7%) | 10/39 (25.6%) | 29/39 (74.4%) | Over 10 |

Each model alone (correct flights, all required tilts):

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| SolarWM | 2/24 (8.3%) | 2/24 (8.3%) | 3/24 (12.5%) | 15/24 (62.5%) | Over 10 |
| SANA-WM | 0/15 (0.0%) | 1/15 (6.7%) | 7/15 (46.7%) | 14/15 (93.3%) | 8.6 [6.7, 10.0] |

### S3: combined series gain, camera plus smoothed reader difference

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 2/27 (7.4%) | 2/27 (7.4%) | 10/27 (37.0%) | 22/27 (81.5%) | 9.8 |
| steep | 0/12 (0.0%) | 0/12 (0.0%) | 1/12 (8.3%) | 9/12 (75.0%) | Over 10 |
| all | 2/39 (5.1%) | 2/39 (5.1%) | 11/39 (28.2%) | 31/39 (79.5%) | Over 10 |

All eligible clips (without the heading condition):

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 2/27 (7.4%) | 2/27 (7.4%) | 10/27 (37.0%) | 22/27 (81.5%) | 9.8 |
| steep | 0/12 (0.0%) | 0/12 (0.0%) | 1/12 (8.3%) | 9/12 (75.0%) | Over 10 |
| all | 2/39 (5.1%) | 2/39 (5.1%) | 11/39 (28.2%) | 31/39 (79.5%) | Over 10 |

Each model alone (correct flights, all required tilts):

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| SolarWM | 2/24 (8.3%) | 2/24 (8.3%) | 5/24 (20.8%) | 17/24 (70.8%) | Over 10 |
| SANA-WM | 0/15 (0.0%) | 0/15 (0.0%) | 6/15 (40.0%) | 14/15 (93.3%) | 8.8 [7.5, 10.0] |

### S4: RMS lean difference of the combined series after removing its mean (deg)

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 1/27 (3.7%) | 2/27 (7.4%) | 2/27 (7.4%) | 8/27 (29.6%) | Over 10 |
| steep | 1/12 (8.3%) | 1/12 (8.3%) | 1/12 (8.3%) | 7/12 (58.3%) | Over 10 |
| all | 2/39 (5.1%) | 3/39 (7.7%) | 3/39 (7.7%) | 15/39 (38.5%) | Over 10 |

All eligible clips (without the heading condition):

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 1/27 (3.7%) | 2/27 (7.4%) | 2/27 (7.4%) | 8/27 (29.6%) | Over 10 |
| steep | 1/12 (8.3%) | 1/12 (8.3%) | 1/12 (8.3%) | 7/12 (58.3%) | Over 10 |
| all | 2/39 (5.1%) | 3/39 (7.7%) | 3/39 (7.7%) | 15/39 (38.5%) | Over 10 |

Each model alone (correct flights, all required tilts):

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| SolarWM | 2/24 (8.3%) | 3/24 (12.5%) | 2/24 (8.3%) | 9/24 (37.5%) | Over 10 |
| SANA-WM | 0/15 (0.0%) | 0/15 (0.0%) | 1/15 (6.7%) | 6/15 (40.0%) | Over 10 |

### S5: worst of the scaled S3 gain and S4 with one limit

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 1/27 (3.7%) | 1/27 (3.7%) | 3/27 (11.1%) | 18/27 (66.7%) | Over 10 |
| steep | 1/12 (8.3%) | 1/12 (8.3%) | 0/12 (0.0%) | 7/12 (58.3%) | Over 10 |
| all | 2/39 (5.1%) | 2/39 (5.1%) | 3/39 (7.7%) | 25/39 (64.1%) | Over 10 |

All eligible clips (without the heading condition):

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| medium | 1/27 (3.7%) | 1/27 (3.7%) | 3/27 (11.1%) | 18/27 (66.7%) | Over 10 |
| steep | 1/12 (8.3%) | 1/12 (8.3%) | 0/12 (0.0%) | 7/12 (58.3%) | Over 10 |
| all | 2/39 (5.1%) | 2/39 (5.1%) | 3/39 (7.7%) | 25/39 (64.1%) | Over 10 |

Each model alone (correct flights, all required tilts):

| Required tilt | 0 deg (false rejections) | 2 deg | 5 deg | 10 deg | Smallest error at 80% (deg) |
|---|---|---|---|---|---|
| SolarWM | 2/24 (8.3%) | 2/24 (8.3%) | 2/24 (8.3%) | 12/24 (50.0%) | Over 10 |
| SANA-WM | 0/15 (0.0%) | 0/15 (0.0%) | 1/15 (6.7%) | 13/15 (86.7%) | 9.6 |

## Extra error kinds (6 clips, correct flights)

| Check | late_4 | constp_5 | constr_5 |
|---|---|---|---|
| S0 | 1/6 | 3/6 | 0/6 |
| S1 | 0/6 | 0/6 | 0/6 |
| S2 | 0/6 | 0/6 | 0/6 |
| S3 | 0/6 | 0/6 | 0/6 |
| S4 | 1/6 | 0/6 | 0/6 |
| S5 | 0/6 | 0/6 | 0/6 |

## H04 control (90 degree view, draw 0, zero-size readings and motion in place of untouched frames and stored poses, roll peak at least 5 degrees)

| Check | B_level | C_mirrored_roll | Both arms | Passes 95% |
|---|---|---|---|---|
| S0 | 33/34 (97.1%) | 19/32 (59.4%) | 52/66 (78.8%) | False |
| S1 | 34/34 (100.0%) | 28/32 (87.5%) | 62/66 (93.9%) | False |
| S2 | 34/34 (100.0%) | 25/32 (78.1%) | 59/66 (89.4%) | False |
| S3 | 34/34 (100.0%) | 28/32 (87.5%) | 62/66 (93.9%) | False |
| S4 | 30/34 (88.2%) | 23/32 (71.9%) | 53/66 (80.3%) | False |
| S5 | 34/34 (100.0%) | 23/32 (71.9%) | 57/66 (86.4%) | False |

## Choice

Winner: **S0** (centre reader gain within 0.5 to 1.5 (limits fixed)).
Smallest error caught in 80% of medium and steep clips: Over 10 degrees.
Rule outcome: no check passed H04; best check kept and reported.
Second round needed (winner above 5 degrees): True.

Final limits are refitted once on all paths and written in `choice.json`.
