"""knock knock 邀约的完整设置页面。

点运行卡片上的齿轮会推入本页（SettingType.INTERFACE），而不是弹一个轻量弹窗。
页面两块内容：

1. **常规设置**：尝试邀约次数 / 达到信赖后继续骚扰 / 记住信赖已满的代理人；
2. **信赖已满代理人名单**：运行中弹过信赖弹窗的人会自动记进来，挑人时直接跳过。
   这里也可以手动添加、改名、调整类型、删除、清空 —— 改完立即写回配置。
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import (
    CaptionLabel,
    ComboBox,
    FluentIcon,
    InfoBar,
    InfoBarPosition,
    LineEdit,
    MessageBox,
    PrimaryPushButton,
    PushButton,
    SimpleCardWidget,
    SubtitleLabel,
    ToolButton,
)

from one_dragon_qt.services.app_setting.app_setting_provider import GroupIdMixin
from one_dragon_qt.utils.config_utils import get_prop_adapter
from one_dragon_qt.widgets.column import Column
from one_dragon_qt.widgets.setting_card.spin_box_setting_card import (
    SpinBoxSettingCard,
)
from one_dragon_qt.widgets.setting_card.switch_setting_card import (
    SwitchSettingCard,
)
from one_dragon_qt.widgets.vertical_scroll_interface import VerticalScrollInterface

from . import const
from .config import KnockKnockConfig, normalize_agent_name

KIND_FULL = 'full'
KIND_ASCEND = 'ascend'
# 下拉框选项：顺序与 index 绑定（0 = full，1 = ascend）
KIND_OPTIONS: tuple[tuple[str, str], ...] = (
    (KIND_FULL, '信赖等阶已满（永久）'),
    (KIND_ASCEND, '当前等阶满值（升阶后恢复）'),
)


class _TrustAgentRow(QWidget):
    """名单里的一行：名字输入框 + 类型下拉框 + 删除按钮。"""

    def __init__(self, page: 'KnockKnockSettingInterface',
                 name: str, kind: str, parent=None) -> None:
        super().__init__(parent)
        self._page = page
        self.agent_name = name

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.name_input = LineEdit(self)
        self.name_input.setText(name)
        self.name_input.setPlaceholderText('代理人名字')
        self.name_input.setClearButtonEnabled(True)
        self.name_input.setMinimumWidth(240)
        self.name_input.editingFinished.connect(self._on_name_edited)
        layout.addWidget(self.name_input)

        self.kind_combo = ComboBox(self)
        self.kind_combo.addItems([label for _, label in KIND_OPTIONS])
        self.kind_combo.setCurrentIndex(
            1 if kind == KIND_ASCEND else 0
        )
        self.kind_combo.setMinimumWidth(250)
        self.kind_combo.currentIndexChanged.connect(self._on_kind_changed)
        layout.addWidget(self.kind_combo)

        layout.addStretch(1)

        self.delete_btn = ToolButton(FluentIcon.DELETE, self)
        self.delete_btn.setToolTip('移出名单，下次运行会重新尝试邀约')
        self.delete_btn.clicked.connect(self._on_delete)
        layout.addWidget(self.delete_btn)

    def _on_name_edited(self) -> None:
        new_name = self.name_input.text().strip()
        if new_name == self.agent_name:
            # 只是首尾空格变化，显示顺手归一化
            self.name_input.setText(self.agent_name)
            return
        if normalize_agent_name(new_name) == '':
            self._page.toast_warning('名字不能为空')
            self.name_input.setText(self.agent_name)
            return
        if not self._page.rename_agent(self.agent_name, new_name):
            self._page.toast_warning(f'「{new_name}」已在名单中')
            self.name_input.setText(self.agent_name)
            return
        self.agent_name = new_name
        self.name_input.setText(new_name)

    def _on_kind_changed(self, index: int) -> None:
        if index < 0 or index >= len(KIND_OPTIONS):
            return
        self._page.set_agent_kind(self.agent_name, KIND_OPTIONS[index][0])

    def _on_delete(self) -> None:
        self._page.remove_agent(self.agent_name)


class KnockKnockSettingInterface(VerticalScrollInterface, GroupIdMixin):
    """knock knock 邀约设置页。"""

    def __init__(self, ctx, parent=None) -> None:
        VerticalScrollInterface.__init__(
            self,
            content_widget=None,
            object_name='knock_knock_setting_interface',
            nav_text_cn='knock knock 邀约',
            nav_icon=FluentIcon.SETTING,
            parent=parent,
        )
        self.ctx = ctx
        self._config: KnockKnockConfig | None = None
        self.rows: list[_TrustAgentRow] = []

    # ─── 页面构建 ─────────────────────────────────────────────────

    def get_content_widget(self) -> QWidget:
        self.content_widget = Column(spacing=8)

        # ── 常规设置 ──
        self.attempts_opt = SpinBoxSettingCard(
            icon='', title='尝试邀约次数',
            content='一天最多点几次「邀约」。成功上限仍是 3 次；'
                    '这个数比 3 大是为了跨过信赖全满、卡升阶任务那些点不动的人',
            minimum=1, maximum=30,
        )
        self.content_widget.add_widget(self.attempts_opt)

        self.continue_opt = SwitchSettingCard(
            icon='', title='达到信赖后继续骚扰代理人',
            content='开着：信赖满级弹窗点「确认」，继续邀约（拿不到更多信赖值，'
                    '但邀约流程能走完）；关着：点「取消」，换下一个',
        )
        self.content_widget.add_widget(self.continue_opt)

        self.remember_opt = SwitchSettingCard(
            icon='', title='记住信赖已满的代理人',
            content='开着：弹过一次信赖弹窗的人记进名单，之后挑人时直接跳过，'
                    '不消耗尝试次数；名单在下方查看和编辑。'
                    '（开启「达到信赖后继续骚扰代理人」时，信赖满级仍会继续邀约，卡升阶仍会跳过）',
        )
        self.content_widget.add_widget(self.remember_opt)

        # ── 信赖已满代理人名单 ──
        self.trust_card = SimpleCardWidget(self.content_widget)
        card_layout = QVBoxLayout(self.trust_card)
        card_layout.setContentsMargins(16, 14, 16, 14)
        card_layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(8)
        header.addWidget(SubtitleLabel('信赖已满代理人名单', self.trust_card))
        self.count_label = CaptionLabel('共 0 个', self.trust_card)
        header.addWidget(self.count_label)
        header.addStretch(1)
        self.clear_btn = PushButton(FluentIcon.DELETE, '清空名单', self.trust_card)
        self.clear_btn.clicked.connect(self._on_clear_clicked)
        header.addWidget(self.clear_btn)
        card_layout.addLayout(header)

        hint = CaptionLabel(
            '运行中弹过信赖弹窗的代理人会自动记进来，挑人时直接跳过。'
            '也可以手动添加、改名或调整类型，修改即时保存。',
            self.trust_card,
        )
        hint.setWordWrap(True)
        card_layout.addWidget(hint)

        add_row = QHBoxLayout()
        add_row.setSpacing(8)
        self.add_name_input = LineEdit(self.trust_card)
        self.add_name_input.setPlaceholderText('输入代理人名字，如「朱鸢」')
        self.add_name_input.setClearButtonEnabled(True)
        self.add_name_input.setMinimumWidth(220)
        self.add_name_input.returnPressed.connect(self._on_add_clicked)
        add_row.addWidget(self.add_name_input, 1)

        self.add_kind_combo = ComboBox(self.trust_card)
        self.add_kind_combo.addItems([label for _, label in KIND_OPTIONS])
        self.add_kind_combo.setMinimumWidth(250)
        add_row.addWidget(self.add_kind_combo)

        self.add_btn = PrimaryPushButton(FluentIcon.ADD, '添加到名单', self.trust_card)
        self.add_btn.clicked.connect(self._on_add_clicked)
        add_row.addWidget(self.add_btn)
        card_layout.addLayout(add_row)

        self.rows_widget = QWidget(self.trust_card)
        self.rows_layout = QVBoxLayout(self.rows_widget)
        self.rows_layout.setContentsMargins(0, 4, 0, 0)
        self.rows_layout.setSpacing(6)
        card_layout.addWidget(self.rows_widget)

        self.content_widget.add_widget(self.trust_card)
        # Column 的条目默认顶端对齐，不给末尾留伸缩项的话，多出来的高度会被
        # 均摊到各卡片之间，看起来像卡片被拉开（改为把空白压到页面底部）
        self.content_widget.add_stretch(1)
        return self.content_widget

    # ─── 显示时加载配置 ───────────────────────────────────────────

    def on_interface_shown(self) -> None:
        VerticalScrollInterface.on_interface_shown(self)
        self._config = self.ctx.run_context.get_config(
            app_id=const.APP_ID,
            instance_idx=self.ctx.current_instance_idx,
            group_id=self.group_id,
        )
        self.attempts_opt.init_with_adapter(
            get_prop_adapter(self._config, 'max_invite_attempts'),
        )
        self.continue_opt.init_with_adapter(
            get_prop_adapter(self._config, 'continue_after_trust_full'),
        )
        self.remember_opt.init_with_adapter(
            get_prop_adapter(self._config, 'remember_trust_full'),
        )
        self._refresh_rows()

    # ─── 名单渲染与操作 ───────────────────────────────────────────

    def _refresh_rows(self) -> None:
        """按配置重画名单区域。"""
        while self.rows_layout.count() > 0:
            item = self.rows_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.rows = []

        entries = self._config.trust_full_agents if self._config else []
        self.count_label.setText(f'共 {len(entries)} 个')
        self.clear_btn.setEnabled(len(entries) > 0)

        if not entries:
            empty = CaptionLabel(
                '暂无记录：运行中遇到信赖弹窗会自动记进来，也可以在上方手动添加。',
                self.rows_widget,
            )
            empty.setWordWrap(True)
            self.rows_layout.addWidget(empty)
            return

        for entry in entries:
            row = _TrustAgentRow(
                self, entry['name'], entry.get('kind', KIND_FULL), self.rows_widget,
            )
            self.rows.append(row)
            self.rows_layout.addWidget(row)

    def rename_agent(self, old_name: str, new_name: str) -> bool:
        if self._config is None:
            return False
        return self._config.rename_trust_agent(old_name, new_name)

    def set_agent_kind(self, name: str, kind: str) -> None:
        if self._config is not None:
            self._config.set_trust_agent_kind(name, kind)

    def remove_agent(self, name: str) -> None:
        if self._config is None:
            return
        if self._config.forget_trust_agent(name):
            self._refresh_rows()

    def _on_add_clicked(self, _checked: bool = False) -> None:
        if self._config is None:
            return
        name = self.add_name_input.text().strip()
        if normalize_agent_name(name) == '':
            self.toast_warning('请先输入代理人名字')
            self.add_name_input.setFocus()
            return
        if self._config.is_known_trust_agent(name):
            self.toast_warning(f'「{name}」已在名单中，可直接在下方修改')
            return
        index = self.add_kind_combo.currentIndex()
        kind = KIND_OPTIONS[index][0] if 0 <= index < len(KIND_OPTIONS) else KIND_FULL
        if self._config.remember_trust_agent(name, kind):
            self.add_name_input.clear()
            self._refresh_rows()
            self.toast_success(f'已添加「{name}」')

    def _on_clear_clicked(self, _checked: bool = False) -> None:
        if self._config is None:
            return
        entries = self._config.trust_full_agents
        if not entries:
            return
        msg = MessageBox(
            title='清空名单',
            content=f'确定把 {len(entries)} 个已记录的代理人都移出名单？\n'
                    '清空后下次运行会重新尝试邀约这些人。',
            parent=self.window(),
        )
        msg.yesButton.setText('清空')
        msg.cancelButton.setText('取消')
        if not msg.exec():
            return
        self._config.clear_trust_agents()
        self._refresh_rows()

    # ─── 提示 ─────────────────────────────────────────────────────

    def toast_warning(self, content: str) -> None:
        InfoBar.warning(
            title='', content=content,
            orient=Qt.Orientation.Horizontal,
            isClosable=True, position=InfoBarPosition.TOP,
            duration=2500, parent=self,
        )

    def toast_success(self, content: str) -> None:
        InfoBar.success(
            title='', content=content,
            orient=Qt.Orientation.Horizontal,
            isClosable=True, position=InfoBarPosition.TOP,
            duration=2000, parent=self,
        )
