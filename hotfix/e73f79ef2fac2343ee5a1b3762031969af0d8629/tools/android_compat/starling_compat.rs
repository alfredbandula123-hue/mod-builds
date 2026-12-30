//! Starling: Horizon's mod API names, on Sunrise's, for a Horizon mod built unchanged (mod-builds' adoption puts
//! this module in each adopted mod with `use crate::starling_compat::*;` in its files). Each is the old call's
//! shape over the new call, nothing more. Generated code of the patch crates names these too.
#![allow(dead_code, unused_imports)]
use mod_api::{ClientHost, ClientModifiers, Hand, Host, ItemStack, LivingRef, PlayerRef};

/// Horizon's `ClientHost::mod_key` and `consume_click`, over a key mapping's handle (`mod_key_mapping`).
pub trait StarlingModKeys {
    fn mod_key(&self, owner: &str, id: &str) -> Option<(String, ClientModifiers)>;
    fn consume_click(&mut self, owner: &str, id: &str) -> bool;
    fn is_mod_key_down(&self, owner: &str, id: &str) -> bool;
    /// Horizon's `ClientHost::is_down(mod_id, id)`.
    fn is_down(&self, owner: &str, id: &str) -> bool {
        self.is_mod_key_down(owner, id)
    }
}

impl StarlingModKeys for dyn ClientHost + '_ {
    fn mod_key(&self, owner: &str, id: &str) -> Option<(String, ClientModifiers)> {
        let mapping = self.mod_key_mapping(owner, id).ok()?;
        mapping
            .binding(self)
            .ok()
            .map(|(key, modifiers)| (key.to_owned(), modifiers))
    }

    fn consume_click(&mut self, owner: &str, id: &str) -> bool {
        self.mod_key_mapping(owner, id)
            .ok()
            .and_then(|mapping| mapping.consume_click(&mut *self).ok())
            .unwrap_or(false)
    }

    fn is_mod_key_down(&self, owner: &str, id: &str) -> bool {
        self.mod_key_mapping(owner, id)
            .ok()
            .and_then(|mapping| mapping.is_down(self).ok())
            .unwrap_or(false)
    }
}

/// Horizon's `PlayerRef::inventory_slots`: every slot with an item, numbered as `with_inventory` numbers them.
pub trait StarlingInventory {
    fn inventory_slots(self, host: &dyn Host) -> Option<Vec<(usize, ItemStack)>>;
    fn inventory(self, host: &dyn Host) -> Option<Vec<(usize, ItemStack)>>;
}

impl StarlingInventory for PlayerRef {
    fn inventory_slots(self, host: &dyn Host) -> Option<Vec<(usize, ItemStack)>> {
        self.with_inventory(host, |view| {
            view.iter()
                .filter_map(|(slot, stack)| stack.project().map(|stack| (slot as usize, stack)))
                .collect()
        })
    }

    fn inventory(self, host: &dyn Host) -> Option<Vec<(usize, ItemStack)>> {
        self.inventory_slots(host)
    }
}

/// Horizon's `LivingRef::hand_item`: the stack in `hand`, if any.
pub trait StarlingHands {
    fn hand_item(self, host: &dyn Host, hand: Hand) -> Option<ItemStack>;
}

impl StarlingHands for LivingRef {
    fn hand_item(self, host: &dyn Host, hand: Hand) -> Option<ItemStack> {
        self.with_hand_item(host, hand, |stack| stack.project()).flatten()
    }
}

/// Horizon's ids were `&str` where Sunrise's are `Option<&str>`: the old text methods, an unknown id as "".
pub trait StarlingId {
    fn to_string(&self) -> String;
    fn is_empty(&self) -> bool;
    fn as_str(&self) -> &str;
    fn starts_with(&self, prefix: &str) -> bool;
    fn ends_with(&self, suffix: &str) -> bool;
}

impl StarlingId for Option<&str> {
    fn to_string(&self) -> String {
        self.unwrap_or_default().to_owned()
    }
    fn is_empty(&self) -> bool {
        self.unwrap_or_default().is_empty()
    }
    fn as_str(&self) -> &str {
        self.unwrap_or_default()
    }
    fn starts_with(&self, prefix: &str) -> bool {
        self.unwrap_or_default().starts_with(prefix)
    }
    fn ends_with(&self, suffix: &str) -> bool {
        self.unwrap_or_default().ends_with(suffix)
    }
}

/// Values Horizon handed as `Option` that Sunrise hands plain: the old `unwrap_or` still reads them.
pub trait StarlingPlain: Sized {
    fn unwrap_or(self, _default: Self) -> Self {
        self
    }
    fn unwrap_or_default(self) -> Self {
        self
    }
}
/// `.ok()` / `.map_or(..)` read a value Horizon handed as a `Result` or an `Option`: the value itself.
pub trait StarlingPlainRead: Sized {
    fn ok(self) -> Option<Self> {
        Some(self)
    }
    fn map_or<U>(self, _default: U, f: impl FnOnce(Self) -> U) -> U {
        f(self)
    }
}
impl StarlingPlainRead for i32 {}
impl StarlingPlainRead for u32 {}
impl StarlingPlainRead for f32 {}
impl StarlingPlainRead for f64 {}
impl StarlingPlainRead for bool {}

/// `.ok()` on what Horizon handed as a `Result` and Sunrise as an `Option`.
pub trait StarlingOptionOk<T> {
    fn ok(self) -> Option<T>;
}
impl<T> StarlingOptionOk<T> for Option<T> {
    fn ok(self) -> Option<T> {
        self
    }
}

/// Text Sunrise lends from the host that Horizon handed owned: `x.id(host).starling_owned()` frees the host again
/// (fixes.py adds it where the host is wanted mutably while the text lives).
pub trait StarlingOwned {
    type Owned;
    fn starling_owned(self) -> Self::Owned;
}
impl StarlingOwned for Option<&str> {
    type Owned = Option<String>;
    fn starling_owned(self) -> Option<String> {
        self.map(str::to_owned)
    }
}
impl StarlingOwned for &str {
    type Owned = String;
    fn starling_owned(self) -> String {
        self.to_owned()
    }
}

/// Horizon's entity tags were strings to iterate; Sunrise's are UTF-16 views.
pub trait StarlingTags {
    fn iter(&self) -> std::vec::IntoIter<String>;
}
impl StarlingTags for mod_api::EntityTags<'_> {
    fn iter(&self) -> std::vec::IntoIter<String> {
        (*self).iter_utf16().map(String::from_utf16_lossy).collect::<Vec<_>>().into_iter()
    }
}

impl StarlingPlain for i32 {}
impl StarlingPlain for u32 {}
impl StarlingPlain for f32 {}
impl StarlingPlain for f64 {}
impl StarlingPlain for bool {}

/// Horizon's `movement_input` event: the old fields over Sunrise's `movement_input_update` input.
/// The adoption renames the hook (`fn movement_input` becomes a `movement_input_update` that builds this, runs the
/// old body and writes it back): the old `forward`/`strafe` are Sunrise's `move_vector` `[left, forward]`.
#[derive(Clone, Copy, Debug, Default)]
pub struct MovementInputEvent {
    pub forward: f32,
    pub strafe: f32,
    pub jump: bool,
    pub sneak: bool,
    pub forward_key: bool,
    pub backward_key: bool,
    pub left_key: bool,
    pub right_key: bool,
    pub sprint: bool,
}

impl MovementInputEvent {
    pub fn of(input: &mod_api::MovementInput) -> Self {
        let keys = input.key_presses;
        Self {
            forward: input.move_vector[1],
            strafe: input.move_vector[0],
            jump: keys.jump,
            sneak: keys.sneak,
            forward_key: keys.forward,
            backward_key: keys.backward,
            left_key: keys.left,
            right_key: keys.right,
            sprint: keys.sprint,
        }
    }

    pub fn write(&self, input: &mut mod_api::MovementInput) {
        input.move_vector = [self.strafe, self.forward];
        let keys = &mut input.key_presses;
        keys.jump = self.jump;
        keys.sneak = self.sneak;
        keys.forward = self.forward_key;
        keys.backward = self.backward_key;
        keys.left = self.left_key;
        keys.right = self.right_key;
        keys.sprint = self.sprint;
    }
}

/// Horizon's level queries that returned lists, over Sunrise's visits (`visit_entities_in` and the rest): the same
/// entities in the same order, `None` where the visit refuses (a stale level, a client, a parked level).
pub trait StarlingLevelEntities {
    fn entities_in(self, host: &dyn Host, min: [f64; 3], max: [f64; 3]) -> Option<Vec<mod_api::EntityRef>>;
    fn all_entities(self, host: &dyn Host) -> Option<Vec<mod_api::EntityRef>>;
    fn online_players(self, host: &dyn Host) -> Option<Vec<PlayerRef>>;
}

impl StarlingLevelEntities for mod_api::LevelRef {
    fn entities_in(self, host: &dyn Host, min: [f64; 3], max: [f64; 3]) -> Option<Vec<mod_api::EntityRef>> {
        let mut found = Vec::new();
        self.visit_entities_in(host, min, max, &mut |entity| {
            found.push(entity);
            core::ops::ControlFlow::Continue(())
        })
        .ok()?;
        Some(found)
    }

    fn all_entities(self, host: &dyn Host) -> Option<Vec<mod_api::EntityRef>> {
        let mut found = Vec::new();
        self.visit_all_entities(host, &mut |entity| {
            found.push(entity);
            core::ops::ControlFlow::Continue(())
        })
        .ok()?;
        Some(found)
    }

    fn online_players(self, host: &dyn Host) -> Option<Vec<PlayerRef>> {
        let mut found = Vec::new();
        self.visit_online_players(host, &mut |player| {
            found.push(player);
            core::ops::ControlFlow::Continue(())
        })
        .ok()?;
        Some(found)
    }
}

/// Horizon's `insert_any` / `extract_any`, which moved what they could and said how much: Sunrise's `insert` and
/// `extract` (its old per-index ones are `insert_at` / `extract_at`), with a handler that answered more than it was
/// asked counted as nothing moved.
pub trait StarlingResources<R> {
    fn insert_any(&self, host: &mut dyn mod_api::ServerHost, tx: &mod_api::TransactionContext, resource: &R, amount: u32)
    -> u32;
    fn extract_any(&self, host: &mut dyn mod_api::ServerHost, tx: &mod_api::TransactionContext, resource: &R, amount: u32)
    -> u32;
}

impl<R, T: mod_api::ResourceHandler<R> + ?Sized> StarlingResources<R> for T {
    fn insert_any(&self, host: &mut dyn mod_api::ServerHost, tx: &mod_api::TransactionContext, resource: &R, amount: u32)
    -> u32 {
        self.insert(host, tx, resource, amount).unwrap_or(0)
    }

    fn extract_any(&self, host: &mut dyn mod_api::ServerHost, tx: &mod_api::TransactionContext, resource: &R, amount: u32)
    -> u32 {
        self.extract(host, tx, resource, amount).unwrap_or(0)
    }
}

/// Names Sunrise keeps at the API's root that Horizon's mods used without importing them (a hook's parameter types
/// the adoption's rules write, or the mod named them through a glob Sunrise no longer has).
pub use mod_api::{ConfigContext, HostSide, PackDiscoveryContext};
/// And every other root name of the API: Horizon's mods reached some through modules or globs that moved (a hook's
/// host trait, `Flow`, a reload context). A name the mod imports or defines itself wins over this glob.
pub use mod_api::*;

/// Horizon's `move_resources(host, from, to, filter, max, tx)` at the root, over Sunrise's `resource_util` one
/// (whose transaction is optional). Since the sync of 27/11 Sunrise's transaction is a `TransactionContext` and the
/// move answers a `TransactionError` around the `Overanswered` Horizon's answered (which a mod can't build itself).
pub fn move_resources<'a, R: 'a>(
    host: &mut dyn mod_api::ServerHost,
    from: &'a mod_api::Capability<dyn mod_api::ResourceHandler<R>>,
    to: &'a mod_api::Capability<dyn mod_api::ResourceHandler<R>>,
    filter: impl Fn(&R) -> bool,
    max: u32,
    tx: &mod_api::TransactionContext,
) -> Result<u32, mod_api::TransactionError<mod_api::Overanswered>> {
    mod_api::resource_util::move_resources(host, from, to, filter, max, Some(tx))
}

/// Horizon's `block_entity_on_load` event: the type and the block entity's handle. Sunrise lends a scope instead,
/// whose view has the handle and whose host the old hook got beside the event (the adoption's rule builds this,
/// runs the old body on it with `subject.host()`).
pub struct BlockEntityOnLoadEvent {
    pub id: mod_api::BlockEntityTypeKey,
    pub entity: mod_api::BlockEntityRef,
}

impl BlockEntityOnLoadEvent {
    pub fn of(event: &mut mod_api::BlockEntityOnLoadEvent<'_>) -> Option<Self> {
        let entity = match &mut event.subject {
            mod_api::BlockEntitySideScope::Server(scope) => scope.with_view(|view| view.handle()),
            mod_api::BlockEntitySideScope::Client(scope) => scope.with_view(|view| view.handle()),
        }?;
        Some(Self { id: event.id, entity })
    }
}

/// Fields Horizon's types had that Sunrise's compute: tools/android_compat/fixes.py turns `x.field` into the call.
pub trait StarlingRespawnData {
    /// Horizon's `RespawnData::pos`: the block of Sunrise's `position`.
    fn starling_respawn_pos(&self) -> [i32; 3];
}

impl StarlingRespawnData for mod_api::RespawnData {
    fn starling_respawn_pos(&self) -> [i32; 3] {
        let pos = self.position.pos();
        [pos.x, pos.y, pos.z]
    }
}

/// An id Horizon handed as `Option<String>` (`.as_deref()` read it) that Sunrise hands as `Option<Option<&str>>`.
pub trait StarlingNestedId {
    fn as_deref(&self) -> Option<&str>;
}

impl StarlingNestedId for Option<Option<&str>> {
    fn as_deref(&self) -> Option<&str> {
        self.flatten()
    }
}


// --- Older Sunrise attachment declarations and tags over this API's descriptor + key model. ---

/// An old static `AttachmentType` declaration: the same fields an older Sunrise mod wrote, held as
/// data so its module-level encode/decode functions can become this API's codec function pointers.
pub struct OldAttachment<T: 'static> {
    pub id: &'static str,
    pub default: fn() -> T,
    pub copy_on_death: bool,
    pub sync: bool,
}

static OLD_ATTACHMENT_KEYS: std::sync::OnceLock<
    std::sync::Mutex<std::collections::HashMap<&'static str, std::sync::Arc<dyn std::any::Any + Send + Sync>>>,
> = std::sync::OnceLock::new();

/// Register an old static attachment as this API's descriptor and remember its issued key under the
/// old id, so the old `get_existing`/`set` calls on the static resolve to the real registered key.
pub fn register_old_attachment<T: Send + Sync + 'static>(
    r: &mut dyn mod_api::Registrar,
    old: &OldAttachment<T>,
    codec: Option<mod_api::AttachmentCodec<T>>,
) -> Result<(), String> {
    let mut descriptor = mod_api::AttachmentDescriptor::new(old.id, old.default);
    if let Some(codec) = codec {
        descriptor = descriptor.serialize(codec);
        if old.copy_on_death {
            descriptor = descriptor.copy_on_death();
        }
    } else if old.copy_on_death {
        // Keep registration behaviour honest: this API refuses copy_on_death without a serializer.
        descriptor = descriptor.copy_on_death();
    }
    let key = r.register_attachment_type(descriptor)?;
    let map = OLD_ATTACHMENT_KEYS.get_or_init(|| std::sync::Mutex::new(std::collections::HashMap::new()));
    map.lock()
        .unwrap_or_else(std::sync::PoisonError::into_inner)
        .insert(old.id, std::sync::Arc::new(key));
    Ok(())
}

impl<T: Send + Sync + 'static> OldAttachment<T> {
    fn key(&self) -> Result<mod_api::AttachmentKey<T>, mod_api::AttachmentError> {
        let map = OLD_ATTACHMENT_KEYS.get_or_init(|| std::sync::Mutex::new(std::collections::HashMap::new()));
        let any = map
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner)
            .get(self.id)
            .cloned()
            .ok_or(mod_api::AttachmentError::StaleKey)?;
        any.downcast_ref::<mod_api::AttachmentKey<T>>()
            .cloned()
            .ok_or(mod_api::AttachmentError::StaleKey)
    }

    /// Old `get_existing(host, holder)`: the existing value, never inserting the default.
    pub fn get_existing(
        &self,
        host: &mut dyn mod_api::Host,
        holder: mod_api::Holder,
    ) -> Result<Option<T>, mod_api::AttachmentError>
    where
        T: Clone,
    {
        self.key()?.get_existing(host, holder, |value| value.cloned())
    }

    /// Old `get(host, holder)`: the value or the default, cloned out of the loan.
    pub fn get(
        &self,
        host: &mut dyn mod_api::Host,
        holder: mod_api::Holder,
    ) -> Result<T, mod_api::AttachmentError>
    where
        T: Clone,
    {
        self.key()?.get(host, holder, |value| value.clone())
    }

    /// Old `set(host, holder, value)`.
    pub fn set(
        &self,
        host: &mut dyn mod_api::Host,
        holder: mod_api::Holder,
        value: T,
    ) -> Result<(), mod_api::AttachmentError> {
        self.key()?.set(host, holder, value)
    }
}

/// Old `host.block_in_tag(block, "minecraft:flowers")`: resolve the tag name through the merged tags.
pub trait StarlingBlockTags {
    fn block_in_tag(&self, block: mod_api::BlockKey, tag: &str) -> Option<bool>;
}

impl StarlingBlockTags for dyn mod_api::Host + '_ {
    fn block_in_tag(&self, block: mod_api::BlockKey, tag: &str) -> Option<bool> {
        let tags = self.tags();
        let id = mod_api::Identifier::parse(tag).ok()?;
        let key = mod_api::Tags::key(tags, &id)?;
        mod_api::Tags::block_in_tag(tags, block, key.typed())
    }
}


/// Old `entity.passengers(host)`: the passengers of an entity as a vector.
pub trait StarlingPassengers {
    fn passengers(self, host: &dyn mod_api::Host) -> Option<Vec<mod_api::EntityRef>>;
}

impl StarlingPassengers for mod_api::EntityRef {
    fn passengers(self, host: &dyn mod_api::Host) -> Option<Vec<mod_api::EntityRef>> {
        let mut out = Vec::new();
        self.visit_passengers(host, &mut |entity| {
            out.push(entity);
            core::ops::ControlFlow::Continue(())
        })
        .ok()?;
        Some(out)
    }
}

/// Old `host.summon(dimension, kind, pos, nbt)` over this API's `level` + `level_summon`.
pub trait StarlingSummon {
    fn summon(
        &mut self,
        dimension: &str,
        kind: &str,
        pos: [f64; 3],
        nbt: mod_api::Compound,
    ) -> Option<u32>;
}

impl StarlingSummon for dyn mod_api::ServerHost + '_ {
    fn summon(
        &mut self,
        dimension: &str,
        kind: &str,
        pos: [f64; 3],
        nbt: mod_api::Compound,
    ) -> Option<u32> {
        let level = self.level(dimension)?;
        let entity = level.summon(self, kind, pos, nbt).ok()??;
        Some(entity.id())
    }
}


/// Old `run_mod_command` event: the invocation fields and source old command handlers read.
pub struct OldCommandInfo {
    pub literals: Vec<String>,
    pub arguments: Vec<mod_api::CommandArgument>,
}

impl OldCommandInfo {
    pub fn argument(&self, name: &str) -> Option<&mod_api::CommandArgumentValue> {
        self.arguments.iter().find(|arg| arg.name == name).map(|arg| &arg.value)
    }
}

pub struct RunModCommandEvent<'a> {
    pub command: OldCommandInfo,
    pub source: &'a mod_api::CommandSource,
}

/// Build an old `RunModCommandEvent` from a new command executor's invocation and source.
pub fn old_command_event<'a>(
    invocation: &mod_api::CommandInvocation,
    source: &'a mod_api::CommandSource,
) -> RunModCommandEvent<'a> {
    RunModCommandEvent {
        command: OldCommandInfo {
            literals: invocation.literals.clone(),
            arguments: invocation.arguments.clone(),
        },
        source,
    }
}


// --- Old GUI drawing/menu screen types over this API's DrawContext and MenuScreen. ---

pub enum GuiDraw {
    Blit {
        texture: String,
        blend: mod_api::client::hud_layout::Blend,
        x: i32,
        y: i32,
        w: i32,
        h: i32,
        uv: [f32; 2],
        src: [i32; 2],
        tex: [i32; 2],
        color: u32,
    },
}

pub trait StarlingOldGuiPaint {
    fn gui_paint(&mut self, draws: &[GuiDraw]) -> Result<(), mod_api::GuiDrawError>;
}

impl StarlingOldGuiPaint for dyn mod_api::DrawContext + '_ {
    fn gui_paint(&mut self, draws: &[GuiDraw]) -> Result<(), mod_api::GuiDrawError> {
        self.draw_gui(&mut |canvas| {
            for draw in draws {
                match draw {
                    GuiDraw::Blit { texture, blend, x, y, w, h, uv, src, tex, color } => {
                        let region = mod_api::GuiBlitRegion::new(*uv, *src, *tex);
                        canvas.blit(
                            texture,
                            [*x as f32, *y as f32, *w as f32, *h as f32],
                            region,
                            *color,
                            *blend,
                        )?;
                    }
                }
            }
            Ok(())
        })
    }
}

pub struct MenuClosedEvent {
    pub uuid: u128,
    pub window: i32,
}

pub struct EntityTickListenedEvent;

#[derive(Clone, Debug, Default)]
pub struct Screen {
    pub width: f32,
    pub height: f32,
    pub slots: Vec<Option<mod_api::ScreenSlot>>,
    pub inventory_x: f32,
    pub inventory_y: f32,
    pub inventory_label: Option<[f32; 2]>,
    pub title_label: Option<[f32; 2]>,
    pub own_labels: bool,
    pub own_background: bool,
}

pub struct ScreenEvent<'a> {
    _marker: core::marker::PhantomData<&'a ()>,
}

pub struct ScreenDrawEvent<'a> {
    pub origin: [f32; 2],
    pub pointer: [i32; 2],
    pub data: &'a [i32],
    pub draw: &'a mut dyn mod_api::DrawContext,
}

pub struct ScreenClickEvent<'a> {
    pub right: bool,
    pub at: [f32; 2],
    _marker: core::marker::PhantomData<&'a ()>,
}

pub struct ScreenTooltipEvent<'a> {
    pub data: &'a [i32],
    pub at: [f32; 2],
    pub lines: &'a mut Vec<(mod_api::Text, u32)>,
}

pub trait OldMenuScreen: Send + Sync + 'static {
    fn screen(&self, _host: &dyn mod_api::Host, _event: &mut ScreenEvent<'_>) -> Option<Screen> {
        None
    }
    fn screen_draw(&self, _host: &dyn mod_api::ClientHost, _event: &mut ScreenDrawEvent<'_>) {}
    fn screen_click(&self, _host: &dyn mod_api::ClientHost, _event: &mut ScreenClickEvent<'_>) -> Option<i32> {
        None
    }
    fn screen_tooltip(&self, _host: &dyn mod_api::ClientHost, _event: &mut ScreenTooltipEvent<'_>) {}
}

pub fn old_menu_screen_factory<P: OldMenuScreen>(
    part: P,
) -> impl mod_api::MenuScreenFactory {
    let part = std::sync::Arc::new(part);
    move |host: &dyn mod_api::ClientHost, _open: mod_api::MenuScreenOpen<'_>| {
        let mut event = ScreenEvent { _marker: core::marker::PhantomData };
        let old = part.screen(host, &mut event)?;
        let layout = mod_api::MenuScreenLayout {
            width: old.width,
            height: old.height,
            slots: old.slots,
            inventory_x: old.inventory_x,
            inventory_y: old.inventory_y,
            inventory_label: old.inventory_label,
            title_label: old.title_label,
            own_labels: old.own_labels,
            own_background: old.own_background,
            ..Default::default()
        };
        let draw_part = part.clone();
        let screen = mod_api::MenuScreen::new(layout).with_draw(move |host, frame, ctx| {
            let mut ev = ScreenDrawEvent { origin: frame.origin, pointer: frame.pointer, data: frame.data, draw: ctx };
            draw_part.screen_draw(host, &mut ev);
        });
        let click_part = part.clone();
        let screen = screen.with_click(move |host, frame, right| {
            let mut ev = ScreenClickEvent {
                right,
                at: frame.at,
                _marker: core::marker::PhantomData,
            };
            click_part.screen_click(host, &mut ev)
        });
        let tip_part = part.clone();
        let screen = screen.with_tooltip(move |host, frame, _slot, lines| {
            let mut ev = ScreenTooltipEvent { data: frame.data, at: frame.at, lines };
            tip_part.screen_tooltip(host, &mut ev);
        });
        Some(screen)
    }
}

// ---- legacy block-entity and menu host helpers ----

pub struct OldBlockEntityEntity {
    pub nbt: mod_api::Compound,
    pub items: Vec<Option<mod_api::ItemStack>>,
    pub data: Vec<i32>,
    pub __original_nbt: mod_api::Compound,
    pub __entity_ref: mod_api::BlockEntityRef,
}

pub struct OldBlockEntityTickEvent {
    pub pos: [i32; 3],
    pub kind: mod_api::BlockEntityTypeKey,
    pub entity: OldBlockEntityEntity,
}

pub fn old_block_entity_tick_event(event: &mut mod_api::BlockEntityTickEvent<'_>) -> OldBlockEntityTickEvent {
    let pos = event.subject.with_view(|v| v.position()).unwrap_or([0, 0, 0]);
    let nbt = event.subject.with_view(|v| v.nbt().clone()).unwrap_or_default();
    let item_slots = event.subject.with_view(|v| v.item_slots()).unwrap_or(0);
    let mut items = Vec::with_capacity(item_slots);
    for i in 0..item_slots {
        let item = event.subject.with_view(|v| v.item_slot(i as u32).and_then(|s| s.to_owned()));
        items.push(item);
    }
    let data = event.subject.with_view(|v| v.data_slots().to_vec()).unwrap_or_default();
    let entity_ref = event.subject.handle();
    OldBlockEntityTickEvent {
        pos,
        kind: event.kind,
        entity: OldBlockEntityEntity {
            nbt: nbt.clone(),
            items,
            data,
            __original_nbt: nbt,
            __entity_ref: entity_ref,
        },
    }
}

pub fn write_back_old_block_entity_tick_event(event: &mut mod_api::BlockEntityTickEvent<'_>, old: &OldBlockEntityTickEvent) {
    event.subject.with_view(|v| {
        for (i, item) in old.entity.items.iter().enumerate() {
            let _ = v.set_item_slot(i as u32, item.clone());
        }
        v.set_data_slots(&old.entity.data);
        for (key, value) in old.entity.nbt.iter() {
            if old.entity.__original_nbt.get(key) != Some(value) {
                v.set_nbt(key.clone(), Some(value.clone()));
            }
        }
        for (key, _) in old.entity.__original_nbt.iter() {
            if !old.entity.nbt.contains_key(key) {
                v.set_nbt(key.clone(), None);
            }
        }
    });
}

pub fn sync_old_block_entity(host: &mut dyn mod_api::ServerHost, event: &OldBlockEntityTickEvent) {
    let _ = event.entity.__entity_ref.sync(host);
}

pub struct OldMenuButtonEvent<'a> {
    pub menu: &'a str,
    pub block: Option<&'a str>,
    pub context: &'a mod_api::item::menu::MenuButtonContext,
    pub entity: OldBlockEntityEntity,
    pub carried: &'a mut Option<mod_api::ItemStack>,
}

pub fn old_menu_button_event<'a>(event: &'a mut mod_api::MenuButtonEvent<'_>) -> OldMenuButtonEvent<'a> {
    let nbt = event.subject.with_view(|v| v.nbt().clone()).unwrap_or_default();
    let item_slots = event.subject.with_view(|v| v.item_slots()).unwrap_or(0);
    let mut items = Vec::with_capacity(item_slots);
    for i in 0..item_slots {
        let item = event.subject.with_view(|v| v.item_slot(i as u32).and_then(|s| s.to_owned()));
        items.push(item);
    }
    let data = event.subject.with_view(|v| v.data_slots().to_vec()).unwrap_or_default();
    let entity_ref = event.subject.handle();
    OldMenuButtonEvent {
        menu: event.menu,
        block: event.block,
        context: event.context,
        entity: OldBlockEntityEntity {
            nbt: nbt.clone(),
            items,
            data,
            __original_nbt: nbt,
            __entity_ref: entity_ref,
        },
        carried: event.carried,
    }
}

pub fn write_back_old_menu_button_event(event: &mut mod_api::MenuButtonEvent<'_>, old: &OldMenuButtonEvent<'_>) {
    event.subject.with_view(|v| {
        for (i, item) in old.entity.items.iter().enumerate() {
            let _ = v.set_item_slot(i as u32, item.clone());
        }
        v.set_data_slots(&old.entity.data);
        for (key, value) in old.entity.nbt.iter() {
            if old.entity.__original_nbt.get(key) != Some(value) {
                v.set_nbt(key.clone(), Some(value.clone()));
            }
        }
        for (key, _) in old.entity.__original_nbt.iter() {
            if !old.entity.nbt.contains_key(key) {
                v.set_nbt(key.clone(), None);
            }
        }
    });
}

// legacy menu host shims
pub trait StarlingLegacyMenus {
    fn close_menu(&mut self, uuid: u128);
    fn open_menu(&mut self, uuid: u128, rows: u8, title: mod_api::Text, items: Vec<Option<mod_api::ItemStack>>, replace: mod_api::MenuReplace) -> Option<i32>;
    fn menu(&mut self, uuid: u128, window: i32) -> Option<mod_api::MenuRef>;
    fn menu_set_items(&mut self, uuid: u128, window: i32, items: Vec<Option<mod_api::ItemStack>>);
}
impl StarlingLegacyMenus for dyn mod_api::ServerHost {
    fn close_menu(&mut self, uuid: u128) {
        if let Some(player) = self.players().server_players().into_iter().find(|p| p.uuid() == uuid) {
            let _ = mod_api::PlayerRef::close_container(player, self);
        }
    }
    fn open_menu(&mut self, uuid: u128, rows: u8, title: mod_api::Text, items: Vec<Option<mod_api::ItemStack>>, replace: mod_api::MenuReplace) -> Option<i32> {
        let player = self.players().server_players().into_iter().find(|p| p.uuid() == uuid)?;
        let menu = player.open_chest_menu(self, rows, title, items, replace).ok()?;
        menu.container_id(self)
    }
    fn menu(&mut self, uuid: u128, window: i32) -> Option<mod_api::MenuRef> {
        let player = self.players().server_players().into_iter().find(|p| p.uuid() == uuid)?;
        let menu = player.container_menu(self)?;
        if menu.container_id(self) == Some(window) { Some(menu) } else { None }
    }
    fn menu_set_items(&mut self, uuid: u128, window: i32, items: Vec<Option<mod_api::ItemStack>>) {
        if let Some(player) = self.players().server_players().into_iter().find(|p| p.uuid() == uuid) {
            if let Some(menu) = player.container_menu(self) {
                if menu.container_id(self) == Some(window) {
                    let _ = menu.set_items(self, items);
                }
            }
        }
    }
}

// legacy ItemPlace::stack shim
pub trait StarlingLegacyItemPlaceStack {
    fn stack(&self, host: &mut dyn mod_api::ServerHost) -> Option<mod_api::ItemStack>;
}
impl StarlingLegacyItemPlaceStack for mod_api::ItemPlace {
    fn stack(&self, host: &mut dyn mod_api::ServerHost) -> Option<mod_api::ItemStack> {
        self.with_stack(host, |v| v.to_owned())
    }
}

// legacy DrawContext widget button shim
pub trait StarlingOldWidgetButton {
    fn widget_button(&mut self, rect: [f32; 4], text: &mod_api::Text, active: bool, hovered: bool) -> bool;
}
impl StarlingOldWidgetButton for dyn mod_api::DrawContext {
    fn widget_button(&mut self, rect: [f32; 4], text: &mod_api::Text, active: bool, _hovered: bool) -> bool {
        let color = if active { 0xFFAAAAAA } else { 0xFF666666 };
        self.fill(rect, color);
        let _ = self.text(&text.to_string(), [rect[0] + 2.0, rect[1] + 2.0], 0xFFFFFFFF, false);
        true
    }
}

// legacy EntityRef::set_velocity shim
pub trait StarlingLegacyVelocity {
    fn set_velocity(self, host: &mut dyn mod_api::ServerHost, velocity: [f64; 3]) -> bool;
}
impl StarlingLegacyVelocity for mod_api::EntityRef {
    fn set_velocity(self, host: &mut dyn mod_api::ServerHost, velocity: [f64; 3]) -> bool {
        self.set_delta_movement(host, velocity).is_ok()
    }
}
