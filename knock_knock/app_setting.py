"""knock knock 邀约的设置入口声明。

框架按文件名约定（app_setting.py / *_app_setting.py）在各插件目录里扫描这个文件，
自动在运行卡片上挂齿轮按钮。现在用 INTERFACE 模式：点齿轮推入一个完整的设置页面，
设置项和「信赖已满代理人名单」都在这一页里查看、增删、修改。
"""

from one_dragon_qt.services.app_setting.app_setting_provider import (
    AppSettingProvider,
    SettingType,
)

from . import const


class KnockKnockAppSetting(AppSettingProvider):
    """knock knock 邀约的设置声明。"""

    app_id: str = const.APP_ID
    setting_type: SettingType = SettingType.INTERFACE

    @staticmethod
    def get_setting_cls() -> type:
        # 惰性导入：界面依赖 Qt，放到真正要显示时才加载
        from .setting_interface import KnockKnockSettingInterface

        return KnockKnockSettingInterface
