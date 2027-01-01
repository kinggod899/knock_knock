"""knock knock 邀约的配置。

只放真正需要玩家改的东西：一天邀约几次、邀约到好感已满时要不要继续往下翻。
坐标和等待时间不在这里 —— 那些是实机标定值，归 screen 常量文件。
"""

from one_dragon.base.operation.application.application_config import ApplicationConfig

from . import const


def normalize_agent_name(name: str) -> str:
    """代理人名字归一化，用于名单比对。

    OCR 读出来的名字可能带空格/间隔号差异（如「维琳娜·艾嘉德」），去掉空白和
    标点再比，避免同一个人因为一次读歪就被当成新名字重复点击。
    """
    if not name:
        return ''
    return ''.join(
        ch for ch in name.strip()
        if not ch.isspace() and ch not in '·•.・-—_'
    )


class KnockKnockConfig(ApplicationConfig):

    def __init__(self, instance_idx: int, group_id: str) -> None:
        ApplicationConfig.__init__(
            self,
            app_id=const.APP_ID,
            instance_idx=instance_idx,
            group_id=group_id,
        )

    @property
    def daily_invite_limit(self) -> int:
        """一天要成功邀约几个代理人。游戏上限是 3，配置只允许 1-3。"""
        value = self.get('daily_invite_limit', 3)
        try:
            limit = int(value)
        except (TypeError, ValueError):
            return 3
        return max(1, min(3, limit))

    @daily_invite_limit.setter
    def daily_invite_limit(self, new_value: int) -> None:
        self.update('daily_invite_limit', max(1, min(3, int(new_value))))

    @property
    def max_invite_attempts(self) -> int:
        """一轮最多尝试邀约几个代理人（点几次「邀约」）。

        为什么需要这个上限：一天只能成功邀约 3 次，但如果角色信赖全满、或者
        卡着升阶任务，那些人是**点不动**的 —— 脚本会一路往下把所有代理人都点
        一遍。用这个数收手，默认 5 次（比 3 次多两次余量，能跨过一两个点不动的）。

        和 daily_invite_limit 的区别：那个是"成功几次就停"，这个是"尝试几次就停"。
        """
        value = self.get('max_invite_attempts', 5)
        try:
            count = int(value)
        except (TypeError, ValueError):
            return 5
        return max(1, min(30, count))

    @max_invite_attempts.setter
    def max_invite_attempts(self, new_value: int) -> None:
        self.update('max_invite_attempts',
                    max(1, min(30, int(new_value))))

    @property
    def continue_after_trust_full(self) -> bool:
        """信赖等阶已满时，要不要继续发起邀约。

        **两种"点不动"要区分开**：
        - 这个开关关着（默认）：点「取消」，换下一个代理人。适合信赖已满就不想
          再浪费次数的情况。
        - 这个开关开着：点「确认」继续邀约。信赖满级只是拿不到更多信赖值，
          邀约本身还能正常完成 —— 想刷聊天内容/凑次数的人会开这个。
        """
        return bool(self.get('continue_after_trust_full', False))

    @continue_after_trust_full.setter
    def continue_after_trust_full(self, new_value: bool) -> None:
        self.update('continue_after_trust_full', bool(new_value))

    @property
    def remember_trust_full(self) -> bool:
        """记住「信赖点不动」的代理人，后续运行直接跳过。

        关着：每次照旧逐个点，点到弹窗再取消 —— 和之前的版本一致。
        开着（默认）：弹过一次信赖弹窗的人记进名单，下次挑人时跳过，
        不消耗尝试次数、也不用等弹窗那几秒。
        开启「达到信赖后继续骚扰代理人」时，仅对 full（信赖满级）仍继续邀约，
        ascend（卡升阶）因无法通过确认继续，仍会跳过。
        """
        return bool(self.get('remember_trust_full', True))

    @remember_trust_full.setter
    def remember_trust_full(self, new_value: bool) -> None:
        self.update('remember_trust_full', bool(new_value))

    @property
    def trust_full_agents(self) -> list[dict[str, str]]:
        """已记录的信赖已满代理人名单。

        每项形如 ``{'name': '朱鸢', 'kind': 'full'}``：
        - ``full``：信赖等阶已满（最高阶，永久点不动）；
        - ``ascend``：信赖卡在当前等阶满值（升阶事件后可能恢复，可手动清掉）。
        存储是普通 list，兼容旧格式（纯字符串项按 full 处理）。
        """
        value = self.get('trust_full_agents', [])
        if not isinstance(value, list):
            return []
        entries: list[dict[str, str]] = []
        for item in value:
            if isinstance(item, dict):
                name = str(item.get('name', '')).strip()
                if name:
                    entries.append({
                        'name': name,
                        'kind': str(item.get('kind', 'full')),
                    })
            elif isinstance(item, str) and item.strip():
                entries.append({'name': item.strip(), 'kind': 'full'})
        return entries

    @trust_full_agents.setter
    def trust_full_agents(self, new_value: list[dict[str, str]]) -> None:
        self.update('trust_full_agents', list(new_value))

    def get_trust_agent_kind(self, name: str) -> str | None:
        """返回代理人在名单中的类型（'full' / 'ascend'），不在名单返回 None。"""
        key = normalize_agent_name(name)
        if key == '':
            return None
        for item in self.trust_full_agents:
            if normalize_agent_name(item['name']) == key:
                return item['kind']
        return None

    def is_known_trust_agent(self, name: str) -> bool:
        """这个代理人是否已在信赖点不动的名单里。"""
        return self.get_trust_agent_kind(name) is not None

    def should_skip_trust_agent(self, name: str) -> bool:
        """挑人时是否应跳过该代理人。

        - 未开启 remember_trust_full：不跳过；
        - kind == 'ascend'（卡升阶事件）：无论是否开启「继续骚扰」，弹窗都只能点取消，
          始终跳过；
        - 其他（'full' 信赖满级）：仅在未开启「继续骚扰」时跳过。
        """
        if not self.remember_trust_full:
            return False
        kind = self.get_trust_agent_kind(name)
        if kind is None:
            return False
        if kind == 'ascend':
            return True
        return not self.continue_after_trust_full

    def remember_trust_agent(self, name: str, kind: str = 'full') -> bool:
        """把代理人记进名单，新记进去返回 True，已在名单里返回 False。"""
        name = (name or '').strip()
        if normalize_agent_name(name) == '' or self.is_known_trust_agent(name):
            return False
        entries = self.trust_full_agents
        entries.append({'name': name, 'kind': kind})
        self.trust_full_agents = entries
        return True

    def forget_trust_agent(self, name: str) -> bool:
        """把某个代理人移出名单，移掉了返回 True。"""
        key = normalize_agent_name(name)
        entries = self.trust_full_agents
        kept = [item for item in entries
                if normalize_agent_name(item['name']) != key]
        if len(kept) == len(entries):
            return False
        self.trust_full_agents = kept
        return True

    def clear_trust_agents(self) -> None:
        """清空整份名单。"""
        self.trust_full_agents = []

    def set_trust_agent_kind(self, name: str, kind: str) -> bool:
        """修改某个代理人的类型（full / ascend），改了返回 True。"""
        key = normalize_agent_name(name)
        entries = self.trust_full_agents
        changed = False
        for item in entries:
            if normalize_agent_name(item['name']) == key:
                item['kind'] = kind
                changed = True
        if changed:
            self.trust_full_agents = entries
        return changed

    def rename_trust_agent(self, old_name: str, new_name: str) -> bool:
        """给名单里的代理人改名，保留顺序和类型。

        新名字和名单里其他人重名（归一化后相同）、或新旧名字为空时返回 False。
        """
        old_key = normalize_agent_name(old_name)
        new_display = (new_name or '').strip()
        new_key = normalize_agent_name(new_display)
        if old_key == '' or new_key == '':
            return False
        entries = self.trust_full_agents
        idx = next((i for i, item in enumerate(entries)
                    if normalize_agent_name(item['name']) == old_key), -1)
        if idx < 0:
            return False
        if any(i != idx and normalize_agent_name(item['name']) == new_key
               for i, item in enumerate(entries)):
            return False
        entries[idx]['name'] = new_display
        self.trust_full_agents = entries
        return True
