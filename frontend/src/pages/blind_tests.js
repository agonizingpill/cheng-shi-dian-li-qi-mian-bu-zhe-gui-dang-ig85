import {workspace} from '../workspace.js';

const readingFields = (suffix, person, depth, width, lines) => [
  {"name": "sheet", "label": "盲测单号", "kind": "text", "initial": "BLIND-NEW"},
  {"name": "code", "label": "读数样条号", "kind": "text", "initial": `CK-BLIND-${suffix}`},
  {"name": "measurer", "label": "测量人", "kind": "text", "initial": person},
  {"name": "depth", "label": "折深 mm", "kind": "float", "initial": depth},
  {"name": "width", "label": "折距 mm", "kind": "float", "initial": width},
  {"name": "lines", "label": "平行线数", "kind": "int", "initial": lines}
];

const page = {
  "title": "盲测读数仲裁",
  "module": "折痕盲测",
  "caption": "盲测单",
  "detail": "两人各量一次，测量人交卷前看不到别人的读数；系统只用别面旗的已签认样条拟合一次折态簇。异簇时保留原簇等待第三人补测，复核员只能按簇结论择一签认，三份各异则退回。",
  "path": "/blind_tests",
  "columns": [
    {"name": "code", "label": "盲测单号"},
    {"name": "flag", "label": "旗面"},
    {"name": "status_label", "label": "状态"},
    {"name": "first_sample", "label": "第一份"},
    {"name": "second_sample", "label": "第二份"},
    {"name": "third_sample", "label": "第三份"},
    {"name": "first_cluster", "label": "一簇号"},
    {"name": "second_cluster", "label": "二簇号"},
    {"name": "third_cluster", "label": "三簇号"},
    {"name": "eligible_samples", "label": "可签认"},
    {"name": "selected_sample", "label": "已签认"},
    {"name": "cluster_token", "label": "簇计算号"}
  ],
  "layout": "stack",
  "view": "table",
  "actions": [
    {
      "name": "open_blind_test",
      "label": "开盲测单",
      "path": "/blind_tests/open-blind-test",
      "fields": [
        {"name": "code", "label": "盲测单号", "kind": "text", "initial": "BLIND-NEW"},
        {"name": "flag", "label": "旗面号", "kind": "text", "initial": "FLAG-A1"}
      ],
      "help": "同一面旗的两套读数挂在同一张盲测单下。",
      "roles": ["operator", "reviewer"],
      "success": "盲测单已开立"
    },
    {
      "name": "submit_first_reading",
      "label": "第一位测量人交卷",
      "path": "/blind_tests/submit-reading",
      "fields": readingFields(1, "测量人甲", 1.25, 4.1, 2),
      "help": "交卷前看不到别人的读数；用相同读数号和内容重试不会新增读数。",
      "roles": ["operator", "reviewer"],
      "success": "第一份已交卷"
    },
    {
      "name": "submit_second_reading",
      "label": "第二位测量人交卷",
      "path": "/blind_tests/submit-reading",
      "fields": readingFields(2, "测量人乙", 1.27, 4.15, 2),
      "help": "两份到齐后才用别面旗的签认样条开算一次折态簇。",
      "roles": ["operator", "reviewer"],
      "success": "第二份已交卷并开算"
    },
    {
      "name": "submit_third_reading",
      "label": "异簇请第三人盲测",
      "path": "/blind_tests/submit-reading",
      "fields": readingFields(3, "测量人丙", 1.25, 4.1, 2),
      "help": "仅当前两份落在不同簇时可提交；隔几天补测仍使用首次保存的簇。",
      "roles": ["operator", "reviewer"],
      "success": "第三份已交卷"
    },
    {
      "name": "sign_blind_reading",
      "label": "复核员择一签认",
      "path": "/blind_tests/sign-reading",
      "fields": [
        {"name": "sheet", "label": "盲测单号", "kind": "text", "initial": "BLIND-NEW"},
        {"name": "sample", "label": "择一签认的初测样条号", "kind": "text", "initial": "CK-BLIND-1"}
      ],
      "help": "同簇可二选一；三测后只能签认与第三份同簇的初测读数，第三份本身不替代初测签认。",
      "roles": ["reviewer"],
      "success": "已签认"
    },
    {
      "name": "return_blind_test",
      "label": "三份各异退回",
      "path": "/blind_tests/return-blind-test",
      "fields": [
        {"name": "sheet", "label": "盲测单号", "kind": "text", "initial": "BLIND-NEW"},
        {"name": "note", "label": "退回说明", "kind": "text", "initial": "三份读数落在不同折态簇"}
      ],
      "help": "三份各异时系统会自动退回；此表单用于复核员补充退回说明。",
      "roles": ["reviewer"],
      "success": "已退回"
    }
  ]
};

export const {title} = page;
export const key = "blind_tests";
export async function render(root, role) {
  await workspace(root, role, page);
}
