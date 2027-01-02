from .adsb import AdsbMilitary
from .ais import AisVessels
from .claims import NarrativeClaims
from .cyber import CyberOutages
from .defense import DefenseMarkets
from .ground import GroundMovement
from .imagery import SatelliteImagery
from .jamming import NavigationInterference
from .notices import LocalMediaNotams
from .prediction import PredictionMarkets
from .proximity import ProximityActivity
from .records import OfficialRecords
from .reports import ConflictReports
from .telegram import TelegramPublic
from .thermal import ThermalHotspots

ALL = {c.name: c for c in (AdsbMilitary, AisVessels, ProximityActivity, PredictionMarkets, DefenseMarkets, SatelliteImagery, NarrativeClaims, LocalMediaNotams,
                               ThermalHotspots, CyberOutages, NavigationInterference, GroundMovement, OfficialRecords, TelegramPublic, ConflictReports)}
