from .administration_views import AdministrationDetailViewTest  # noqa
from .administration_views import (AdministrationSummaryViewTest,
                                   AdministrationUpdateViewTest,
                                   UpdateAdministrationDataItemTest,
                                   UpdateSummaryViewTest)
from .background_info_views import (  # noqa
    BackgroundInfoViewTest, CreateBackgroundInfoNotDefaultDemographicViewTest,
    CreateBackgroundInfoViewTest, StudyRedirectTests)
from .contact_views import AdministrationContactViewTest  # noqa
from .instruction_views import InstructionDetailViewTest  # noqa
from .pdf_detail_views import PDFAdministrationDetailViewTest  # noqa
from .richtext_render import StudyRichTextRoundTripTest  # noqa
from .participant_guards import NoBackpageCompletionSignalsTest  # noqa
from .participant_guards import (NoBackpageFlowTest,  # noqa
                                 RandomUrlGeneratorTest,
                                 ReusableLinkSettingTest, SaveAnswerTest)
from .participant_links import (ParticipantFlowByLinkTest,  # noqa
                                ParticipantPagesByLinkTest)
from .participant_urls import ParticipantUrlTest  # noqa
from .complexity_labels import ComplexityLabelTest  # noqa
from .language_map import LanguageMapTest  # noqa
from .demographic_filename import NoDemographicsFilenameTest  # noqa
