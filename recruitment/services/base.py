from abc import ABC, abstractmethod


class BaseRecruitmentService(ABC):

    @abstractmethod
    def get_queryset(self):
        pass

    @abstractmethod
    def get_by_id(self, object_id):
        pass

    @abstractmethod
    def get_all(self):
        pass