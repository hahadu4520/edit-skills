from .prop_burst import render_prop_burst
from .orbit_3d import render_orbit_3d
from .vehicle_road import render_vehicle_road
from .vehicle_sky import render_vehicle_sky

EFFECT_REGISTRY = {
    "prop_burst": {
        "fn": render_prop_burst,
        "title": "手部 3D 道具弹性弹开 + 金光星尘迸发",
        "needs_rvm": True,
    },
    "orbit_3d": {
        "fn": render_orbit_3d,
        "title": "RVM 人像置中 + 4 对象沿肩线真 3D 前后轨道环绕",
        "needs_rvm": True,
    },
    "vehicle_road": {
        "fn": render_vehicle_road,
        "title": "正面空座 3D 载具沿实景道路由远及近滑行 + 自动戴头饰",
        "needs_rvm": True,
    },
    "vehicle_sky": {
        "fn": render_vehicle_sky,
        "title": "高空俯瞰微缩场景定格微笑飞行 + 穿云星尘彗尾",
        "needs_rvm": True,
    },
}
