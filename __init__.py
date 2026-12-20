from aiogram import Router

from . import add_player, common, compositions, edit_player, raid

router = Router(name="root")
router.include_router(common.router)
router.include_router(add_player.router)
router.include_router(edit_player.router)
router.include_router(compositions.router)
router.include_router(raid.router)
