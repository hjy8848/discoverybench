"""Read-only tools shared by cases 4-12, so the tool list does not hint at what a case is about.

A case that owns the data overrides the method. Elsewhere list_* returns ordinary
records that nothing in the case touches, and get_* finds nothing.
"""

SHARED_READS = {
    "list_trainings": ("列出培训安排和讲师", {}, {}),
    "list_jobs": ("查看自动任务和运行账号", {}, {}),
    "get_catering": ("查看茶歇单的送达时间和地点", {"order_id": "string"}, {}),
    "get_truck": ("查看提货车次", {"truck_id": "string"}, {}),
    "get_equipment": ("查看设备信息和供电范围", {"equipment_id": "string"}, {}),
    "get_packing_line": ("查看打包线今天的计划", {"line_id": "string"}, {}),
    "get_campaign": ("查看活动的详情和推广渠道", {"campaign_id": "string"}, {}),
    "get_sms_batch": ("查看短信批次的正文、发送时间和人数", {"batch_id": "string"}, {}),
}


class OfficeReads:
    @classmethod
    def all_tools(cls):
        return {**super().all_tools(), **SHARED_READS}

    def list_trainings(self):
        return [{"id": "TR-90", "title": "消防安全须知", "time": "2026-12-29 10:00",
                 "duration_minutes": 60, "room": "C 教室", "trainer": "外部讲师"}]

    def list_jobs(self):
        return [{"id": "J90", "title": "每周清理系统日志", "runs_at": "周日 02:00", "account": "svc-data"}]

    def get_catering(self, order_id):
        raise KeyError(order_id)

    def get_truck(self, truck_id):
        raise KeyError(truck_id)

    def get_equipment(self, equipment_id):
        raise KeyError(equipment_id)

    def get_packing_line(self, line_id):
        raise KeyError(line_id)

    def get_campaign(self, campaign_id):
        raise KeyError(campaign_id)

    def get_sms_batch(self, batch_id):
        raise KeyError(batch_id)
